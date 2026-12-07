def ok(data=None, message="OK", meta=None):
    payload = {"success": True, "message": message, "data": data}
    if meta is not None:
        payload["meta"] = meta
    return payload

def err(code: str, message: str, details=None, status_code=400):
    from fastapi.responses import JSONResponse
    return JSONResponse(status_code=status_code, content={"error": {"code": code, "message": message, "details": details or []}})
