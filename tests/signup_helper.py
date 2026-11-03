"""Sign up through the API in tests. Lecturer requests need a staff ID photo since 2 Nov, so those go to
/auth/signup/lecturer with a small generated picture."""
import io


def staff_id_png() -> bytes:
    from PIL import Image
    buf = io.BytesIO()
    Image.new("RGB", (60, 40), (40, 90, 160)).save(buf, "PNG")
    return buf.getvalue()


def post_signup(c, payload: dict):
    if payload.get("role") == "lecturer":
        data = {k: v for k, v in payload.items() if k != "role"}
        return c.post("/auth/signup/lecturer", data=data, files={"staff_id": ("id.png", staff_id_png(), "image/png")})
    return c.post("/auth/signup", json=payload)
