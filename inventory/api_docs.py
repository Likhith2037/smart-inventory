from django.http import JsonResponse
from django.urls import URLPattern, URLResolver, get_resolver
from django.shortcuts import render


def _routes(patterns, prefix=""):
    for route in patterns:
        path = prefix + str(route.pattern)
        if isinstance(route, URLResolver):
            if path.startswith("admin/"):
                continue
            yield from _routes(route.url_patterns, path)
        elif path.startswith("api/"):
            path = __import__("re").sub(r"<(?:\w+:)?(\w+)>", r"{\1}", path)
            callback = route.callback
            view_class = getattr(callback, "cls", None) or getattr(callback, "view_class", None)
            methods = getattr(view_class, "http_method_names", ["get"])
            if view_class:
                methods = [name for name in methods if hasattr(view_class, name)]
            yield "/" + path, [method for method in methods if method in ("get","post","patch","delete","put")]


def _object(properties, required=()):
    return {"type": "object", "properties": properties, "required": list(required)}


def _body(path):
    string = {"type": "string"}
    positive = {"type": "integer", "minimum": 1, "maximum": 2147483647}
    if path == "/api/auth/login/":
        return _object({"username": string, "password": {"type": "string", "writeOnly": True}}, ("username", "password"))
    if path.endswith("password-reset/"):
        return _object({"email": {"type": "string", "format": "email"}}, ("email",))
    if path.endswith("password-reset/confirm/"):
        return _object({"uid": string, "token": string, "password": {"type": "string", "writeOnly": True}}, ("uid", "token", "password"))
    if path.endswith(("/issues/", "/receipts/")):
        return _object({"quantity": positive}, ("quantity",))
    if path.endswith("/threshold/"):
        return _object({"reorder_threshold": {"type": "integer", "minimum": 0, "maximum": 2147483647}}, ("reorder_threshold",))
    if path == "/api/products/":
        return _object({"name": {"type": "string", "maxLength": 100}, "sku": {"type": "string", "maxLength": 30}, "location": string}, ("name", "sku", "location"))
    if path == "/api/products/{product_id}/":
        return _object({"name": {"type": "string", "maxLength": 100}, "version": positive})
    if path == "/api/products/image/":
        return _object({"sku": string, "image": {"type": "string", "format": "binary"}}, ("sku", "image"))
    if path == "/api/stock/receipt-imports/":
        return _object({"reference": {"type": "string", "maxLength": 64}, "file": {"type": "string", "format": "binary"}}, ("reference", "file"))
    if path == "/api/purchase-orders/":
        return _object({"reference": {"type": "string", "format": "uuid"}, "balance_id": positive, "vendor": string, "quantity": positive}, ("reference", "balance_id", "vendor", "quantity"))
    if path.endswith("/actions/"):
        return _object({"action": {"type": "string", "enum": ["accept", "decline", "cancel", "receive"]}}, ("action",))
    if path == "/api/chat/":
        return _object({"question": {"type": "string", "maxLength": 500}}, ("question",))
    if path == "/api/admin/users/":
        return _object({"username": string, "email": {"type": "string", "format": "email"}, "password": {"type": "string", "writeOnly": True},
            "roles": {"type": "array", "items": {"type": "string", "enum": ["Admin", "Manager", "Storekeeper", "Vendor"]}},
            "locations": {"type": "array", "items": positive}, "active": {"type": "boolean"}}, ("username", "email", "roles", "locations"))
    return _object({})


def schema(request):
    paths = {}
    for path,methods in _routes(get_resolver().url_patterns):
        operation = paths.setdefault(path, {})
        for method in methods:
            params = []
            import re
            for name in re.findall(r"{(\w+)}", path):
                params.append({"name":name, "in":"path","required":True,"schema":{"type":"integer"}})
            operation[method] = {
                "summary": method.upper() + " " + path,
                "description": "Role, body and error contracts are described in /api-docs/ and docs/API.md.",
                "parameters":params,
                "responses":{
                    "200":{"description":"Successful read or replay"},
                    "201":{"description":"Created"},
                    "204":{"description":"Deleted"},
                    "400":{"description":"Invalid fields"},
                    "401":{"description":"Sign in required or session ended"},
                    "403":{"description":"Role or location denied"},
                    "404":{"description":"Missing or inaccessible resource"},
                    "409":{"description":"Insufficient stock, history, stale version or conflicting reference"},
                    "429":{"description":"Rate limit reached; Retry-After is returned"},
                },
                "security":[] if "/auth/login/" in path or "password-reset" in path or path in ("/api/health/","/api/ready/","/api/schema/") else [{"bearerAuth":[]}],
            }
            operation[method]["operationId"] = method + "_" + path.strip("/").replace("/", "_").replace("{", "").replace("}", "").replace(".", "_")
            if method in ("post", "patch", "put"):
                media = "multipart/form-data" if path in ("/api/products/image/", "/api/stock/receipt-imports/") else "application/json"
                operation[method]["requestBody"] = {"required": True, "content": {media: {"schema": _body(path)}}}
            if method == "post" and path.endswith(("/issues/", "/receipts/")):
                operation[method]["parameters"].append({"name": "Idempotency-Key", "in": "header", "required": False, "schema": {"type": "string", "format": "uuid"}})
            if method == "get" and path in ("/api/stock/", "/api/products/", "/api/dashboard/low-stock/", "/api/forecasts/", "/api/purchase-orders/", "/api/admin/audit/"):
                operation[method]["parameters"].append({"name": "page", "in": "query", "schema": {"type": "integer", "minimum": 1}})
            if method == "get" and path in ("/api/stock/", "/api/products/", "/api/reports/stock.pdf", "/api/reports/stock.xlsx"):
                for name in (("search", "ordering") if path == "/api/products/" else ("search", "location", "low_stock", "ordering")):
                    operation[method]["parameters"].append({"name": name, "in": "query", "schema": {"type": "string"}})
    return JsonResponse({"openapi":"3.0.3","info":{"title":"Smart Inventory API","version":"1.0"},
                         "paths":paths,"components":{"securitySchemes":{"bearerAuth":{"type":"http","scheme":"bearer","bearerFormat":"JWT"}}}})


def docs(request):
    return render(request,"inventory/api_docs.html")
