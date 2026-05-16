"""
Mylar3 client for CBL import.
Uses session-based authentication (CherryPy routes, not API key).
"""

from __future__ import annotations
import json
import os
import urllib.request
import urllib.parse
import urllib.error
import http.cookiejar

GQL_TIMEOUT = 60


class Mylar3Client:
    def __init__(self, url: str, username: str | None = None, password: str | None = None,
                 api_key: str | None = None):
        self.url = url.rstrip("/")
        self.username = username
        self.password = password
        self.api_key = api_key
        self.jar = http.cookiejar.CookieJar()
        self.opener = urllib.request.build_opener(
            urllib.request.HTTPCookieProcessor(self.jar)
        )

    def _request(self, method: str, path: str, data: dict | bytes | None = None,
                 headers: dict | None = None, files: dict | None = None,
                 form_data: dict | None = None) -> dict:
        url = f"{self.url}{path}"

        if files or form_data:
            boundary = "----Mylar3CBLBoundary"
            body = self._encode_multipart(files or {}, form_data or {}, boundary)
            req = urllib.request.Request(url, data=body, method=method)
            req.add_header("Content-Type", f"multipart/form-data; boundary={boundary}")
        elif isinstance(data, bytes):
            req = urllib.request.Request(url, data=data, method=method)
            req.add_header("Content-Type", "application/json")
        elif data:
            req = urllib.request.Request(url, data=urllib.parse.urlencode(data).encode(), method=method)
        else:
            req = urllib.request.Request(url, method=method)

        if headers:
            for k, v in headers.items():
                req.add_header(k, v)

        try:
            with self.opener.open(req, timeout=GQL_TIMEOUT) as resp:
                raw = resp.read().decode("utf-8", errors="replace")
                try:
                    return json.loads(raw)
                except json.JSONDecodeError:
                    return {"raw": raw[:500]}
        except urllib.error.HTTPError as e:
            err = e.read().decode(errors="replace")[:500]
            return {"error": f"HTTP {e.code}: {err}"}
        except Exception as e:
            return {"error": str(e)}

    def _encode_multipart(self, files: dict, form_data: dict, boundary: str) -> bytes:
        body = b""
        for field_name, file_path in files.items():
            filename = os.path.basename(file_path)
            body += f"--{boundary}\r\n".encode()
            body += f'Content-Disposition: form-data; name="{field_name}"; filename="{filename}"\r\n'.encode()
            body += b"Content-Type: application/xml\r\n\r\n"
            with open(file_path, "rb") as f:
                body += f.read()
            body += b"\r\n"
        for field_name, value in form_data.items():
            body += f"--{boundary}\r\n".encode()
            body += f'Content-Disposition: form-data; name="{field_name}"\r\n\r\n'.encode()
            body += str(value).encode()
            body += b"\r\n"
        body += f"--{boundary}--\r\n".encode()
        return body

    def login(self) -> bool:
        if not self.username or not self.password:
            return True

        # Login via form POST
        data = {
            "username": self.username,
            "password": self.password,
            "redirect": "/",
        }
        result = self._request("POST", "/auth_login", data=data)
        for cookie in self.jar:
            if cookie.name in ("session", "mylar_session"):
                return True
        return False

    def get_version(self) -> str:
        headers = {}
        if self.api_key:
            headers["X-API-Key"] = self.api_key
        result = self._request("GET", f"/api?cmd=getVersion&apikey={self.api_key}" if self.api_key else "/api?cmd=getVersion",
                               headers=headers)
        if "error" in result:
            return "unknown"
        return result.get("current_version", "unknown")

    def check_cbl(self, file_path: str) -> dict:
        """Validate/preview a CBL file."""
        return self._request("POST", "/checkCBLFile", files={"cblFile": file_path})

    def process_cbl(self, file_path: str, issuesonly: str = "false",
                    ignorearchived: str = "false") -> dict:
        """Import a CBL file into Mylar3."""
        return self._request("POST", "/processCBLFile",
                             files={"cblFile": file_path},
                             form_data={"issuesonly": issuesonly,
                                        "ignorearchived": ignorearchived})
