import json
import os
import sys

sys.path.append(os.path.join(os.path.dirname(__file__), "fleet-readiness2"))

openapi_spec = {
    "openapi": "3.0.0",
    "info": {
        "title": "Fleet Readiness & Autonomous Maintenance API",
        "description": "Multi-Agent Fleet Telemetry, SOP Knowledge RAG, and Inventory Management API for Watsonx Orchestrate",
        "version": "1.0.0"
    },
    "servers": [
        {
            "url": "http://localhost:8000",
            "description": "Local Agent Server"
        }
    ],
    "paths": {
        "/api/agent1/telemetry/{vehicle_id}": {
            "get": {
                "summary": "Agent 1: Get Vehicle Telemetry & Diagnostics",
                "operationId": "getVehicleTelemetry",
                "description": "Queries fleet CSV data to retrieve sensor readings, fault codes, and diagnostic anomalies.",
                "parameters": [
                    {
                        "name": "vehicle_id",
                        "in": "path",
                        "required": True,
                        "schema": {"type": "string", "example": "V-12"}
                    }
                ],
                "responses": {
                    "200": {
                        "description": "Telemetry and fault information",
                        "content": {
                            "application/json": {
                                "schema": {
                                    "type": "object",
                                    "properties": {
                                        "vehicle_id": {"type": "string"},
                                        "operational_status": {"type": "string"},
                                        "active_error_code": {"type": "string"},
                                        "has_active_fault": {"type": "boolean"},
                                        "telemetry": {"type": "object"}
                                    }
                                }
                            }
                        }
                    }
                }
            }
        },
        "/api/agent2/sop/{error_code}": {
            "get": {
                "summary": "Agent 2: Retrieve Repair SOP from Manuals RAG",
                "operationId": "retrieveRepairSOP",
                "description": "Searches technical manual documents for the repair procedure, required spare parts, and labor hours.",
                "parameters": [
                    {
                        "name": "error_code",
                        "in": "path",
                        "required": True,
                        "schema": {"type": "string", "example": "E-201"}
                    }
                ],
                "responses": {
                    "200": {
                        "description": "SOP and bill of materials",
                        "content": {
                            "application/json": {
                                "schema": {
                                    "type": "object",
                                    "properties": {
                                        "error_code": {"type": "string"},
                                        "sop_name": {"type": "string"},
                                        "root_cause": {"type": "string"},
                                        "required_parts": {"type": "array"},
                                        "estimated_labor_hours": {"type": "number"}
                                    }
                                }
                            }
                        }
                    }
                }
            }
        },
        "/api/agent3/readiness": {
            "post": {
                "summary": "Agent 3: Assess Readiness & Parts Availability",
                "operationId": "assessFleetReadiness",
                "description": "Checks parts inventory and calculates operational readiness score.",
                "requestBody": {
                    "required": True,
                    "content": {
                        "application/json": {
                            "schema": {
                                "type": "object",
                                "properties": {
                                    "vehicle_id": {"type": "string"},
                                    "has_active_fault": {"type": "boolean"},
                                    "error_code": {"type": "string"},
                                    "required_parts": {"type": "array"},
                                    "labor_hours": {"type": "number"}
                                }
                            }
                        }
                    }
                },
                "responses": {
                    "200": {
                        "description": "Readiness assessment & parts availability",
                        "content": {
                            "application/json": {
                                "schema": {
                                    "type": "object"
                                }
                            }
                        }
                    }
                }
            }
        },
        "/api/agent3/execute_work_order": {
            "post": {
                "summary": "Agent 3: Execute Approved Maintenance Action",
                "operationId": "executeMaintenanceAction",
                "description": "Deducts parts from inventory, logs work order, and updates vehicle status.",
                "requestBody": {
                    "required": True,
                    "content": {
                        "application/json": {
                            "schema": {
                                "type": "object",
                                "properties": {
                                    "vehicle_id": {"type": "string"},
                                    "error_code": {"type": "string"},
                                    "action_description": {"type": "string"},
                                    "parts_to_use": {"type": "array"},
                                    "labor_hours": {"type": "number"},
                                    "approved_by": {"type": "string"}
                                }
                            }
                        }
                    }
                },
                "responses": {
                    "200": {
                        "description": "Confirmation of file updates and work order dispatch",
                        "content": {
                            "application/json": {
                                "schema": {
                                    "type": "object"
                                }
                            }
                        }
                    }
                }
            }
        }
    }
}

with open("fleet-readiness2/openapi_spec.json", "w") as f:
    json.dump(openapi_spec, f, indent=2)

print("OpenAPI spec generated at fleet-readiness2/openapi_spec.json")
