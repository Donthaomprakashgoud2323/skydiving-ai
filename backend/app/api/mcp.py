from datetime import datetime, timezone
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import desc
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.mcp.executor import execute_mcp_tool, probe_mcp_server
from app.models.entities import AuditLog, MCPServer, ToolExecution, User
from app.schemas.schemas import (
    MCPExecuteRequest,
    MCPServerCreate,
    MCPServerResponse,
    MCPServerUpdate,
    ToolExecutionResponse,
)
from app.security.auth import get_current_user

router = APIRouter(prefix="/mcp", tags=["MCP Integrations"])


@router.get("/servers", response_model=List[MCPServerResponse])
def list_mcp_servers(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    servers = db.query(MCPServer).all()
    servers.sort(key=lambda s: (0 if s.is_builtin else 1, s.name))
    return servers


@router.post("/servers", response_model=MCPServerResponse, status_code=status.HTTP_201_CREATED)
def add_mcp_server(
    payload: MCPServerCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    existing = db.query(MCPServer).filter((MCPServer.slug == payload.slug) | (MCPServer.name == payload.name)).first()
    if existing:
        raise HTTPException(status_code=409, detail="An MCP server with this name or slug already exists.")
    srv = MCPServer(
        name=payload.name.strip(),
        slug=payload.slug.strip(),
        category=payload.category,
        description=payload.description,
        transport=payload.transport,
        endpoint_url=(payload.endpoint_url or "").strip(),
        permission_level=payload.permission_level,
        available_tools=payload.available_tools,
        is_builtin=False,
        requires_credentials=False,
        status="disconnected" if payload.endpoint_url else "unconfigured",
        health_message="Server added. Click Test & Connect to verify live reachability.",
    )
    db.add(srv)
    db.add(
        AuditLog(
            user_id=current_user.id,
            actor=current_user.username,
            action="mcp_server_added",
            resource_type="mcp_server",
            level="info",
            status="success",
            details={"name": srv.name, "slug": srv.slug},
        )
    )
    db.commit()
    db.refresh(srv)
    return srv


@router.patch("/servers/{server_id}", response_model=MCPServerResponse)
def update_mcp_server(
    server_id: str,
    payload: MCPServerUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    srv = db.query(MCPServer).filter(MCPServer.id == server_id).first()
    if not srv:
        raise HTTPException(status_code=404, detail="MCP server not found.")
    if payload.endpoint_url is not None:
        srv.endpoint_url = payload.endpoint_url.strip()
    if payload.permission_level is not None:
        if payload.permission_level not in ("allow", "ask", "deny"):
            raise HTTPException(status_code=400, detail="permission_level must be allow, ask, or deny.")
        srv.permission_level = payload.permission_level
    if payload.description is not None:
        srv.description = payload.description
    if payload.config is not None:
        merged = dict(srv.config or {})
        merged.update(payload.config)
        srv.config = merged
    db.commit()
    db.refresh(srv)
    return srv


@router.delete("/servers/{server_id}")
def delete_mcp_server(
    server_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    srv = db.query(MCPServer).filter(MCPServer.id == server_id).first()
    if not srv:
        raise HTTPException(status_code=404, detail="MCP server not found.")
    if srv.is_builtin:
        raise HTTPException(status_code=400, detail="Built-in MCP servers cannot be deleted; disconnect or deny instead.")
    db.delete(srv)
    db.commit()
    return {"deleted": server_id}


@router.post("/servers/{server_id}/connect", response_model=MCPServerResponse)
async def connect_mcp_server(
    server_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    srv = db.query(MCPServer).filter(MCPServer.id == server_id).first()
    if not srv:
        raise HTTPException(status_code=404, detail="MCP server not found.")
    new_status, health_msg, tools = await probe_mcp_server(srv)
    srv.status = new_status
    srv.health_message = health_msg
    srv.available_tools = tools
    srv.last_checked_at = datetime.now(timezone.utc)
    db.add(
        AuditLog(
            user_id=current_user.id,
            actor=current_user.username,
            action="mcp_server_probed",
            resource_type="mcp_server",
            resource_id=srv.id,
            level="info" if new_status == "connected" else "warning",
            status=new_status,
            details={"slug": srv.slug, "message": health_msg},
        )
    )
    db.commit()
    db.refresh(srv)
    return srv


@router.post("/servers/{server_id}/disconnect", response_model=MCPServerResponse)
def disconnect_mcp_server(
    server_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    srv = db.query(MCPServer).filter(MCPServer.id == server_id).first()
    if not srv:
        raise HTTPException(status_code=404, detail="MCP server not found.")
    srv.status = "disconnected"
    srv.health_message = "Disconnected manually by user."
    srv.last_checked_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(srv)
    return srv


@router.post("/servers/{server_id}/execute", response_model=ToolExecutionResponse)
async def execute_tool(
    server_id: str,
    payload: MCPExecuteRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    srv = db.query(MCPServer).filter(MCPServer.id == server_id).first()
    if not srv:
        raise HTTPException(status_code=404, detail="MCP server not found.")
    execution = await execute_mcp_tool(
        db=db,
        server=srv,
        tool_name=payload.tool_name,
        args=payload.args,
        agent_code=payload.agent_code,
        user_id=current_user.id,
    )
    return execution


@router.get("/tools")
def list_all_tools(
    only_connected: bool = False,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = db.query(MCPServer)
    if only_connected:
        q = q.filter(MCPServer.status == "connected")
    servers = q.all()
    tools = []
    for srv in servers:
        for tool in srv.available_tools or []:
            tools.append(
                {
                    "server_id": srv.id,
                    "server_name": srv.name,
                    "server_slug": srv.slug,
                    "server_status": srv.status,
                    "permission_level": srv.permission_level,
                    **tool,
                }
            )
    return {"tools": tools, "count": len(tools)}


@router.get("/executions", response_model=List[ToolExecutionResponse])
def list_executions(
    limit: int = Query(50, ge=1, le=200),
    status_filter: Optional[str] = Query(None, alias="status"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = db.query(ToolExecution)
    if status_filter:
        q = q.filter(ToolExecution.status == status_filter)
    return q.order_by(desc(ToolExecution.created_at)).limit(limit).all()
