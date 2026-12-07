"""New uploads must live under uploads/<tenant_id>/."""

import io
from uuid import uuid4

from PIL import Image
from starlette.datastructures import Headers, UploadFile

from app.services.images import delete_file, save_upload
from app.tenant.context import clear_current_tenant, set_current_tenant


def _png_upload() -> UploadFile:
    buf = io.BytesIO()
    Image.new("RGB", (2, 2), "blue").save(buf, format="PNG")
    return UploadFile(
        file=io.BytesIO(buf.getvalue()),
        filename="test.png",
        headers=Headers({"content-type": "image/png"}),
    )


def test_save_upload_uses_tenant_directory():
    tenant_id = uuid4()
    set_current_tenant(tenant_id)
    path = None
    try:
        path = save_upload(_png_upload(), listing_id=999)
        assert str(tenant_id) in path.parts
        assert path.is_file()
    finally:
        if path is not None:
            delete_file(path)
            for parent in (path.parent, path.parent.parent):
                try:
                    parent.rmdir()
                except OSError:
                    pass
        clear_current_tenant()
