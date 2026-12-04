"""Bookmarklet отправляет черновик в URL-фрагменте, сохранение подтверждается формой."""

import json


def bookmarklet(origin: str) -> str:
    destination = json.dumps(origin.rstrip("/") + "/capture")
    return (
        "javascript:(()=>{if(!['http:','https:'].includes(location.protocol)){return;}"
        "const p=new URLSearchParams({url:location.href.slice(0,2048),"
        "title:document.title.slice(0,300),text:String(window.getSelection()).slice(0,2000)});"
        f"window.open({destination}+'#'+p.toString(),'_blank','noopener,noreferrer');"
        "})()"
    )


def login_destination(value: str) -> str:
    # Разрешаем только известный путь. Внешние URL и //host сюда не проходят.
    return "/capture" if value == "/capture" else "/"
