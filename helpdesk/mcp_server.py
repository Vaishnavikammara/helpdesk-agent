"""MCP server that exposes a few narrow Postgres operations over stdio.

There is deliberately no "run this SQL" tool. Every query is fixed and
parameterised, and the database role it connects with cannot read salaries,
national IDs or bank accounts, so no prompt can talk the agent into them.
"""

import os
from typing import Annotated, Literal

import psycopg
from mcp.server.fastmcp import FastMCP
from psycopg.rows import dict_row
from pydantic import Field

mcp = FastMCP("helpdesk-postgres", log_level="WARNING")

EmployeeId = Annotated[str, Field(pattern=r"^E\d{3}$", description="Employee ID, for example E102")]


async def query(sql: str, params: tuple) -> list[dict]:
    async with await psycopg.AsyncConnection.connect(
        os.environ["DATABASE_URL"], row_factory=dict_row, connect_timeout=5
    ) as conn:
        cursor = await conn.execute(sql, params)
        return await cursor.fetchall()


async def employee_rows(sql: str, employee_id: str, empty: str) -> dict:
    """Run a per-employee query, telling 'unknown employee' apart from 'no rows'."""
    employee = await query("SELECT employee_id, full_name FROM employees WHERE employee_id = %s", (employee_id,))
    if not employee:
        return {"error": f"No employee with ID {employee_id}."}
    rows = await query(sql, (employee_id,))
    return {**employee[0], **({"results": rows} if rows else {"note": empty})}


@mcp.tool()
async def get_employee(employee_id: EmployeeId) -> dict:
    """Get an employee's name, contact details, department, job title, manager, location and start date."""
    return await employee_rows(
        """SELECT e.full_name, e.email, e.phone, e.department, e.job_title, e.location,
                  e.start_date::text, e.manager_id, m.full_name AS manager_name
           FROM employees e LEFT JOIN employees m ON m.employee_id = e.manager_id
           WHERE e.employee_id = %s""",
        employee_id,
        "No details on record.",
    )


@mcp.tool()
async def get_leave_balance(employee_id: EmployeeId) -> dict:
    """Get an employee's annual and sick leave for their most recent year: entitled, carried over, used and remaining days."""
    return await employee_rows(
        # trim_scale turns 4.0 into 4, which reads better aloud
        """SELECT year, leave_type, trim_scale(entitled_days)::text AS entitled_days,
                  trim_scale(carried_over)::text AS carried_over, trim_scale(used_days)::text AS used_days,
                  trim_scale(entitled_days + carried_over - used_days)::text AS remaining_days
           FROM leave_balances b
           WHERE employee_id = %s
             AND year = (SELECT max(year) FROM leave_balances WHERE employee_id = b.employee_id)
           ORDER BY leave_type""",
        employee_id,
        "No leave balance on record.",
    )


@mcp.tool()
async def get_devices(employee_id: EmployeeId) -> dict:
    """List the laptops, monitors and other equipment assigned to an employee, with warranty dates."""
    return await employee_rows(
        """SELECT asset_tag, device_type, model, assigned_on::text, warranty_until::text
           FROM devices WHERE employee_id = %s ORDER BY asset_tag""",
        employee_id,
        "No devices assigned.",
    )


@mcp.tool()
async def get_tickets(employee_id: EmployeeId) -> dict:
    """List an employee's HR and IT support tickets and their status, newest first."""
    return await employee_rows(
        """SELECT 'HD-' || ticket_id AS ticket, category, priority, title, description, status,
                  created_at::date::text AS created_on
           FROM tickets WHERE employee_id = %s ORDER BY created_at DESC LIMIT 10""",
        employee_id,
        "No tickets on record.",
    )


@mcp.tool()
async def create_ticket(
    employee_id: EmployeeId,
    category: Literal["HR", "IT"],
    title: Annotated[str, Field(min_length=3, max_length=120)],
    description: Annotated[str, Field(min_length=3, max_length=2000)],
    priority: Literal["low", "normal", "high"] = "normal",
) -> dict:
    """Open a support ticket for an employee. Only call this when the user has asked for a ticket and given an employee ID."""
    try:
        rows = await query(
            """INSERT INTO tickets (employee_id, category, priority, title, description)
               VALUES (%s, %s, %s, %s, %s)
               RETURNING 'HD-' || ticket_id AS ticket, status""",
            (employee_id, category, priority, title, description),
        )
    except psycopg.errors.ForeignKeyViolation:
        return {"error": f"No employee with ID {employee_id}."}
    return rows[0]


if __name__ == "__main__":
    import asyncio
    import sys

    if sys.platform == "win32":  # psycopg's async mode needs the selector loop
        with asyncio.Runner(loop_factory=asyncio.SelectorEventLoop) as runner:
            runner.run(mcp.run_stdio_async())
    else:
        mcp.run()
