"""Limite do tamanho do corpo de qualquer requisição (achado B-6 da rodada 2 do pentest).

Sem isto, qualquer pessoa, mesmo sem login, mandava 50 MB (ou 5 GB) de JSON para `/auth/login`
e a API lia tudo na memória antes de recusar. As rotas JSON nunca passam de poucos KB; o upload
tem o limite próprio (`API_MAX_UPLOAD_MB`). Conta também o corpo enviado em partes (chunked),
que chega sem `Content-Length`.
"""

from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

LIMITE_JSON = 64 * 1024


def _mensagem(limite: int) -> str:
    return f"corpo da requisição acima de {limite // 1024} KB"


def _eh_upload(scope: Scope) -> bool:
    return scope["method"] == "POST" and scope["path"].rstrip("/") == "/ppcs"


class LimiteDoCorpo:
    def __init__(self, app: ASGIApp, *, limite_upload: int, limite_json: int = LIMITE_JSON):
        self.app = app
        self.limite_upload = limite_upload
        self.limite_json = limite_json

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        upload = _eh_upload(scope)
        limite = self.limite_upload if upload else self.limite_json
        # No upload, o middleware do A-1 confere o login antes do tamanho: sem login, 401
        if not upload:
            tamanho = dict(scope["headers"]).get(b"content-length", b"")
            if tamanho.isdigit() and int(tamanho) > limite:
                await JSONResponse({"detail": _mensagem(limite)}, 413)(scope, receive, send)
                return

        recebidos = 0
        app_respondeu = False  # a aplicação já mandou o cabeçalho da resposta
        barrado = False  # este middleware respondeu 413 no meio do corpo

        async def receber() -> Message:
            nonlocal recebidos, barrado
            if barrado:
                return {"type": "http.disconnect"}
            mensagem = await receive()
            if mensagem["type"] == "http.request":
                recebidos += len(mensagem.get("body", b""))
                if recebidos > limite and not app_respondeu:
                    # Responde já e, para a aplicação, a conexão caiu: ela para de ler
                    barrado = True
                    await JSONResponse({"detail": _mensagem(limite)}, 413)(scope, receive, send)
                    return {"type": "http.disconnect"}
            return mensagem

        async def enviar(mensagem: Message) -> None:
            nonlocal app_respondeu
            if barrado:
                return  # a resposta já foi o 413
            if mensagem["type"] == "http.response.start":
                app_respondeu = True
            await send(mensagem)

        try:
            await self.app(scope, receber, enviar)
        except Exception:
            if not barrado:  # o erro da aplicação ao ver a "desconexão" não interessa
                raise
