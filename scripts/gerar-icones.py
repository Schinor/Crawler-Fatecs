"""Gera os ícones do site a partir de apps/web/public/icone.svg.

Uso, pela raiz: uv run python scripts/gerar-icones.py

- apple-touch-icon.png (180 px): atalho na tela inicial do celular;
- favicon.ico (16, 32 e 48 px): pedido automaticamente por navegadores antigos.

O .ico guarda PNGs dentro (formato aceito desde o Windows Vista), então não precisa do Pillow:
o PyMuPDF, que o projeto já usa, desenha o SVG.
"""

import struct
from pathlib import Path

import pymupdf

PUBLICO = Path(__file__).resolve().parents[1] / "apps" / "web" / "public"
SVG = PUBLICO / "icone.svg"


def png(lado: int, margem: int = 0, fundo: tuple[int, int, int] | None = None) -> bytes:
    """O SVG desenhado num quadrado de `lado` px, com `margem` px de folga em volta."""
    doc = pymupdf.open(stream=SVG.read_bytes(), filetype="svg")
    pagina = doc[0]
    escala = (lado - 2 * margem) / pagina.rect.width
    desenho = pagina.get_pixmap(matrix=pymupdf.Matrix(escala, escala), alpha=fundo is None)
    if not margem and fundo is None:
        return desenho.tobytes("png")
    cor = fundo or (255, 255, 255)
    final = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, lado, lado), fundo is None)
    final.set_rect(final.irect, (*cor, 0) if fundo is None else cor)
    desenho.set_origin(margem, margem)  # o desenho vai para o meio, com a folga em volta
    final.copy(desenho, desenho.irect)
    return final.tobytes("png")


def ico(tamanhos: list[int]) -> bytes:
    imagens = [png(t) for t in tamanhos]
    cabecalho = struct.pack("<HHH", 0, 1, len(imagens))
    deslocamento = 6 + 16 * len(imagens)
    entradas, dados = b"", b""
    for lado, imagem in zip(tamanhos, imagens, strict=True):
        largura = 0 if lado >= 256 else lado  # 0 quer dizer 256 no formato .ico
        entradas += struct.pack(
            "<BBBBHHII", largura, largura, 0, 0, 1, 32, len(imagem), deslocamento + len(dados)
        )
        dados += imagem
    return cabecalho + entradas + dados


if __name__ == "__main__":
    # O iOS recorta os cantos e não usa transparência: fundo branco e um respiro em volta
    (PUBLICO / "apple-touch-icon.png").write_bytes(png(180, margem=18, fundo=(255, 255, 255)))
    (PUBLICO / "favicon.ico").write_bytes(ico([16, 32, 48]))
    print(f"Ícones gravados em {PUBLICO}")
