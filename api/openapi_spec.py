"""
SmartShop POS - OpenAPI/Swagger Specification
API documentation এবং interactive API explorer
"""
import os
import sys

try:
    from version import __version__
except ImportError:  # run from inside api/ — version.py is in the repo root
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    from version import __version__


def get_openapi_spec() -> dict:
    """OpenAPI 3.0 specification return করুন"""
    return {
        # "openapi" is the specification format version, not the app version.
        "openapi": "3.0.0",
        "info": {
            "title": "SmartShop POS API",
            "version": __version__,
            "description": "Complete POS system API for SmartShop",
            "contact": {
                "name": "SmartShop Support",
                "email": "support@smartshop.local"
            }
        },
        "servers": [
            {
                "url": "http://localhost:5000/api",
                "description": "Development server"
            },
            {
                "url": "https://api.smartshop.local/api",
                "description": "Production server"
            }
        ],
        "paths": {
            "/health": {
                "get": {
                    "tags": ["System"],
                    "summary": "System health check",
                    "operationId": "healthCheck",
                    "responses": {
                        "200": {
                            "description": "System is healthy",
                            "content": {
                                "application/json": {
                                    "schema": {
                                        "type": "object",
                                        "properties": {
                                            "status": {"type": "string"},
                                            "version": {"type": "string"},
                                            "environment": {"type": "string"}
                                        }
                                    }
                                }
                            }
                        }
                    }
                }
            },
            "/csrf-token": {
                "get": {
                    "tags": ["Security"],
                    "summary": "Get CSRF token",
                    "operationId": "getCsrfToken",
                    "responses": {
                        "200": {
                            "description": "CSRF token generated",
                            "content": {
                                "application/json": {
                                    "schema": {
                                        "type": "object",
                                        "properties": {
                                            "csrf_token": {"type": "string"},
                                            "token_name": {"type": "string"}
                                        }
                                    }
                                }
                            }
                        }
                    }
                }
            },
            "/login": {
                "post": {
                    "tags": ["Authentication"],
                    "summary": "User login",
                    "operationId": "userLogin",
                    "requestBody": {
                        "required": True,
                        "content": {
                            "application/json": {
                                "schema": {
                                    "type": "object",
                                    "properties": {
                                        "username": {"type": "string"},
                                        "password": {"type": "string"}
                                    },
                                    "required": ["username", "password"]
                                }
                            }
                        }
                    },
                    "responses": {
                        "200": {
                            "description": "Login successful",
                            "content": {
                                "application/json": {
                                    "schema": {
                                        "type": "object",
                                        "properties": {
                                            "success": {"type": "boolean"},
                                            "user": {
                                                "type": "object",
                                                "properties": {
                                                    "id": {"type": "integer"},
                                                    "username": {"type": "string"},
                                                    "full_name": {"type": "string"},
                                                    "email": {"type": "string"},
                                                    "role_id": {"type": "integer"}
                                                }
                                            },
                                            "session_id": {"type": "string"}
                                        }
                                    }
                                }
                            }
                        },
                        "401": {
                            "description": "Invalid credentials"
                        }
                    }
                }
            },
            "/sales": {
                "get": {
                    "tags": ["Sales"],
                    "summary": "List all sales",
                    "operationId": "listSales",
                    "parameters": [
                        {
                            "name": "limit",
                            "in": "query",
                            "schema": {"type": "integer", "default": 50}
                        },
                        {
                            "name": "offset",
                            "in": "query",
                            "schema": {"type": "integer", "default": 0}
                        }
                    ],
                    "responses": {
                        "200": {
                            "description": "Sales list retrieved",
                            "content": {
                                "application/json": {
                                    "schema": {
                                        "type": "object",
                                        "properties": {
                                            "success": {"type": "boolean"},
                                            "data": {
                                                "type": "array",
                                                "items": {
                                                    "type": "object",
                                                    "properties": {
                                                        "id": {"type": "integer"},
                                                        "invoice_no": {"type": "string"},
                                                        "customer_id": {"type": "integer"},
                                                        "total_amount": {"type": "number"},
                                                        "created_at": {"type": "string"}
                                                    }
                                                }
                                            }
                                        }
                                    }
                                }
                            }
                        }
                    }
                },
                "post": {
                    "tags": ["Sales"],
                    "summary": "Create new sale",
                    "operationId": "createSale",
                    "requestBody": {
                        "required": True,
                        "content": {
                            "application/json": {
                                "schema": {
                                    "type": "object",
                                    "properties": {
                                        "customer_id": {"type": "integer"},
                                        "items": {
                                            "type": "array",
                                            "items": {
                                                "type": "object",
                                                "properties": {
                                                    "product_id": {"type": "integer"},
                                                    "quantity": {"type": "integer"},
                                                    "unit_price": {"type": "number"}
                                                }
                                            }
                                        },
                                        "discount": {"type": "number", "default": 0},
                                        "tax": {"type": "number", "default": 0},
                                        "paid_amount": {"type": "number"}
                                    },
                                    "required": ["items"]
                                }
                            }
                        }
                    },
                    "responses": {
                        "201": {
                            "description": "Sale created successfully"
                        },
                        "400": {
                            "description": "Invalid sale data"
                        }
                    }
                }
            },
            "/customers": {
                "get": {
                    "tags": ["Customers"],
                    "summary": "List all customers",
                    "operationId": "listCustomers",
                    "responses": {
                        "200": {
                            "description": "Customers list retrieved"
                        }
                    }
                },
                "post": {
                    "tags": ["Customers"],
                    "summary": "Create new customer",
                    "operationId": "createCustomer",
                    "requestBody": {
                        "required": True,
                        "content": {
                            "application/json": {
                                "schema": {
                                    "type": "object",
                                    "properties": {
                                        "name": {"type": "string"},
                                        "phone": {"type": "string"},
                                        "email": {"type": "string"},
                                        "address": {"type": "string"}
                                    },
                                    "required": ["name", "phone"]
                                }
                            }
                        }
                    },
                    "responses": {
                        "201": {
                            "description": "Customer created successfully"
                        }
                    }
                }
            },
            "/products": {
                "get": {
                    "tags": ["Products"],
                    "summary": "List all products",
                    "operationId": "listProducts",
                    "responses": {
                        "200": {
                            "description": "Products list retrieved"
                        }
                    }
                },
                "post": {
                    "tags": ["Products"],
                    "summary": "Create new product",
                    "operationId": "createProduct",
                    "requestBody": {
                        "required": True,
                        "content": {
                            "application/json": {
                                "schema": {
                                    "type": "object",
                                    "properties": {
                                        "name": {"type": "string"},
                                        "sale_price": {"type": "number"},
                                        "stock_quantity": {"type": "integer"},
                                        "category": {"type": "string"},
                                        "barcode": {"type": "string"}
                                    },
                                    "required": ["name", "sale_price"]
                                }
                            }
                        }
                    },
                    "responses": {
                        "201": {
                            "description": "Product created successfully"
                        }
                    }
                }
            }
        },
        "components": {
            "schemas": {
                "Error": {
                    "type": "object",
                    "properties": {
                        "success": {"type": "boolean"},
                        "message": {"type": "string"},
                        "error": {"type": "string"}
                    }
                },
                "User": {
                    "type": "object",
                    "properties": {
                        "id": {"type": "integer"},
                        "username": {"type": "string"},
                        "full_name": {"type": "string"},
                        "email": {"type": "string"},
                        "role_id": {"type": "integer"}
                    }
                },
                "Customer": {
                    "type": "object",
                    "properties": {
                        "id": {"type": "integer"},
                        "name": {"type": "string"},
                        "phone": {"type": "string"},
                        "email": {"type": "string"},
                        "address": {"type": "string"},
                        "total_purchase": {"type": "number"}
                    }
                },
                "Product": {
                    "type": "object",
                    "properties": {
                        "id": {"type": "integer"},
                        "name": {"type": "string"},
                        "barcode": {"type": "string"},
                        "sale_price": {"type": "number"},
                        "stock_quantity": {"type": "integer"},
                        "category": {"type": "string"}
                    }
                },
                "Sale": {
                    "type": "object",
                    "properties": {
                        "id": {"type": "integer"},
                        "invoice_no": {"type": "string"},
                        "customer_id": {"type": "integer"},
                        "total_amount": {"type": "number"},
                        "discount": {"type": "number"},
                        "tax": {"type": "number"},
                        "paid_amount": {"type": "number"},
                        "due_amount": {"type": "number"},
                        "created_at": {"type": "string"}
                    }
                }
            },
            "securitySchemes": {
                "sessionAuth": {
                    "type": "apiKey",
                    "in": "cookie",
                    "name": "session_id"
                },
                "csrf": {
                    "type": "apiKey",
                    "in": "header",
                    "name": "X-CSRF-Token"
                }
            }
        },
        "security": [
            {"sessionAuth": []},
            {"csrf": []}
        ],
        "tags": [
            {"name": "System", "description": "System endpoints"},
            {"name": "Security", "description": "Security-related endpoints"},
            {"name": "Authentication", "description": "User authentication"},
            {"name": "Sales", "description": "Sales management"},
            {"name": "Customers", "description": "Customer management"},
            {"name": "Products", "description": "Product management"}
        ]
    }


def setup_api_docs(app):
    """Flask app এ API documentation setup করুন"""
    from flask import jsonify, redirect

    @app.route('/api/docs', methods=['GET'])
    def api_docs():
        """API documentation page"""
        return redirect('/api/docs/swagger-ui.html')

    @app.route('/api/docs/openapi.json', methods=['GET'])
    def openapi_json():
        """OpenAPI specification JSON"""
        return jsonify(get_openapi_spec())

    @app.route('/api/docs/swagger-ui.html', methods=['GET'])
    def swagger_ui():
        """Swagger UI"""
        return '''
        <!DOCTYPE html>
        <html>
        <head>
            <title>SmartShop POS API - Swagger UI</title>
            <link rel="stylesheet" type="text/css" href="https://cdnjs.cloudflare.com/ajax/libs/swagger-ui/4.1.3/swagger-ui.min.css">
        </head>
        <body>
            <div id="swagger-ui"></div>
            <script src="https://cdnjs.cloudflare.com/ajax/libs/swagger-ui/4.1.3/swagger-ui.min.js"></script>
            <script>
            SwaggerUIBundle({
                url: "/api/docs/openapi.json",
                dom_id: '#swagger-ui',
                presets: [
                    SwaggerUIBundle.presets.apis,
                    SwaggerUIBundle.SwaggerUIStandalonePreset
                ],
                layout: "BaseLayout"
            })
            </script>
        </body>
        </html>
        '''
