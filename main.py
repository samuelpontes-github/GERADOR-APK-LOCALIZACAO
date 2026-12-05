import re
import threading
import inspect
from urllib.parse import unquote
import requests
import flet as ft

USER_AGENT = "LocalizacaoCEPApp/1.0 (contato@localizacaocep.app)"


def extrair_coordenadas_de_texto(texto: str):
    if not texto:
        return None

    texto_limpo = unquote(texto.strip())

    urls = re.findall(r"https?://[^\s]+", texto_limpo)
    for url in urls:
        coords = _extrair_par_lat_lon(url)
        if coords:
            return coords

        try:
            resp = requests.get(
                url,
                headers={"User-Agent": "Mozilla/5.0"},
                allow_redirects=True,
                timeout=10,
            )
            url_final = unquote(resp.url)
            coords = _extrair_par_lat_lon(url_final)
            if coords:
                return coords

            coords = _extrair_par_lat_lon(resp.text[:50000])
            if coords:
                return coords
        except Exception:
            pass

    return _extrair_par_lat_lon(texto_limpo)


def _extrair_par_lat_lon(conteudo: str):
    padroes = [
        r"geo:([-+]?\d{1,2}\.\d+)\s*,\s*([-+]?\d{1,3}\.\d+)",
        r"@([-+]?\d{1,2}\.\d+)\s*,\s*([-+]?\d{1,3}\.\d+)",
        r"[?&](?:q|ll|query|center|destination|sll)=([-+]?\d{1,2}\.\d+)\s*,\s*([-+]?\d{1,3}\.\d+)",
        r"/search/([-+]?\d{1,2}\.\d+)\s*,\s*([-+]?\d{1,3}\.\d+)",
        r"!3d([-+]?\d{1,2}\.\d+)!4d([-+]?\d{1,3}\.\d+)",
        r"([-+]?\d{1,2}\.\d{4,})\s*,\s*([-+]?\d{1,3}\.\d{4,})",
    ]
    for padrao in padroes:
        match = re.search(padrao, conteudo)
        if match:
            try:
                lat = float(match.group(1))
                lon = float(match.group(2))
                if -90.0 <= lat <= 90.0 and -180.0 <= lon <= 180.0:
                    return (lat, lon)
            except ValueError:
                continue
    return None


def consultar_endereco_completo(lat: float, lon: float) -> dict:
    url = "https://nominatim.openstreetmap.org/reverse"
    params = {
        "format": "jsonv2",
        "lat": f"{lat:.7f}",
        "lon": f"{lon:.7f}",
        "addressdetails": 1,
        "accept-language": "pt-BR",
    }
    headers = {"User-Agent": USER_AGENT}
    resp = requests.get(url, params=params, headers=headers, timeout=12)
    resp.raise_for_status()
    data = resp.json()

    addr = data.get("address", {})

    rua = (
        addr.get("road")
        or addr.get("pedestrian")
        or addr.get("footway")
        or addr.get("street")
        or addr.get("residential")
        or addr.get("path")
        or ""
    )
    numero = addr.get("house_number") or "S/N"
    bairro = (
        addr.get("suburb")
        or addr.get("neighbourhood")
        or addr.get("quarter")
        or addr.get("city_district")
        or ""
    )
    cidade = (
        addr.get("city")
        or addr.get("town")
        or addr.get("village")
        or addr.get("municipality")
        or ""
    )
    estado = addr.get("state") or ""
    cep = (addr.get("postcode") or "").strip()

    digitos_cep = re.sub(r"\D", "", cep)
    if len(digitos_cep) == 8:
        cep = f"{digitos_cep[:5]}-{digitos_cep[5:]}"
    elif not cep and rua and cidade and estado:
        cep_viacep = _buscar_cep_viacep(estado, cidade, rua)
        if cep_viacep:
            cep = cep_viacep

    partes = []
    if rua:
        partes.append(f"{rua}, {numero}" if numero != "S/N" else rua)
    if bairro:
        partes.append(bairro)
    if cidade and estado:
        partes.append(f"{cidade} - {estado}")
    elif cidade:
        partes.append(cidade)
    if cep:
        partes.append(f"CEP: {cep}")

    endereco_formatado = ", ".join(partes) if partes else data.get("display_name", "Endereço não identificado")

    return {
        "endereco_completo": endereco_formatado,
        "rua": rua,
        "numero": numero,
        "bairro": bairro,
        "cidade": cidade,
        "estado": estado,
        "cep": cep if cep else "CEP não informado no mapa",
        "lat": lat,
        "lon": lon,
    }


def _buscar_cep_viacep(estado: str, cidade: str, rua: str) -> str:
    mapa_uf = {
        "Acre": "AC", "Alagoas": "AL", "Amapá": "AP", "Amazonas": "AM",
        "Bahia": "BA", "Ceará": "CE", "Distrito Federal": "DF", "Espírito Santo": "ES",
        "Goiás": "GO", "Maranhão": "MA", "Mato Grosso": "MT", "Mato Grosso do Sul": "MS",
        "Minas Gerais": "MG", "Pará": "PA", "Paraíba": "PB", "Paraná": "PR",
        "Pernambuco": "PE", "Piauí": "PI", "Rio de Janeiro": "RJ", "Rio Grande do Norte": "RN",
        "Rio Grande do Sul": "RS", "Rondônia": "RO", "Roraima": "RR", "Santa Catarina": "SC",
        "São Paulo": "SP", "Sergipe": "SE", "Tocantins": "TO",
    }
    uf = mapa_uf.get(estado, estado if len(estado) == 2 else "")
    if not uf:
        return ""
    try:
        url = f"https://viacep.com.br/ws/{uf}/{cidade}/{rua}/json/"
        r = requests.get(url, timeout=6)
        if r.status_code == 200:
            lista = r.json()
            if isinstance(lista, list) and len(lista) > 0:
                return lista[0].get("cep", "")
    except Exception:
        pass
    return ""


async def _clipboard_task(page: ft.Page, texto: str):
    """Executa o clipboard sem passar uma lambda não-coroutine ao run_task."""
    if hasattr(page, "set_clipboard"):
        resultado = page.set_clipboard(texto)
        if inspect.isawaitable(resultado):
            await resultado
        return
    if hasattr(ft, "Clipboard"):
        clip = ft.Clipboard()
        resultado = clip.set(texto)
        if inspect.isawaitable(resultado):
            await resultado


def _set_clipboard_safe(page: ft.Page, texto: str):
    """Agenda apenas uma função async no Flet, evitando o erro do run_task."""
    page.run_task(_clipboard_task, page, texto)


def _get_clipboard_safe(page: ft.Page) -> str:
    if hasattr(page, "get_clipboard"):
        val = page.get_clipboard()
        if isinstance(val, str):
            return val
    return ""


def _mostrar_aviso(page: ft.Page, mensagem: str, cor_fundo: str = "#166534"):
    try:
        sb = ft.SnackBar(
            content=ft.Text(mensagem, size=16, color="#FFFFFF"),
            bgcolor=cor_fundo,
        )
        if hasattr(page, "show_dialog"):
            page.show_dialog(sb)
        else:
            page.overlay.append(sb)
            sb.open = True
            page.update()
    except Exception:
        page.update()


def main(page: ft.Page):
    page.title = "Localização com CEP"
    page.bgcolor = "#0F172A"
    page.theme_mode = ft.ThemeMode.DARK
    page.padding = 0

    endereco_atual = {"texto": ""}

    titulo = ft.Text(
        "📍 Localização para Endereço",
        size=24,
        weight=ft.FontWeight.BOLD,
        color="#F8FAFC",
        text_align=ft.TextAlign.CENTER,
    )

    subtitulo = ft.Text(
        "No WhatsApp, toque na localização e escolha abrir com este aplicativo.",
        size=15,
        color="#CBD5E1",
        text_align=ft.TextAlign.CENTER,
    )

    status_text = ft.Text(
        "Aguardando localização do WhatsApp...",
        size=16,
        weight=ft.FontWeight.W_600,
        color="#38BDF8",
        text_align=ft.TextAlign.CENTER,
    )

    loader = ft.ProgressRing(visible=False, color="#38BDF8", width=38, height=38)

    txt_endereco = ft.Text(
        "Nenhum endereço carregado ainda.",
        size=18,
        weight=ft.FontWeight.BOLD,
        color="#FFFFFF",
        selectable=True,
        text_align=ft.TextAlign.CENTER,
    )

    txt_cep = ft.Text(
        "",
        size=22,
        weight=ft.FontWeight.BOLD,
        color="#4ADE80",
        selectable=True,
        text_align=ft.TextAlign.CENTER,
    )

    txt_coords = ft.Text(
        "",
        size=13,
        color="#94A3B8",
        text_align=ft.TextAlign.CENTER,
    )

    feedback_copia = ft.Text(
        "",
        size=16,
        weight=ft.FontWeight.BOLD,
        color="#4ADE80",
        text_align=ft.TextAlign.CENTER,
    )

    def copiar_endereco(e):
        if not endereco_atual["texto"]:
            feedback_copia.value = "⚠️ Busque uma localização primeiro."
            feedback_copia.color = "#FBBF24"
            page.update()
            return

        _set_clipboard_safe(page, endereco_atual["texto"])
        feedback_copia.value = "✅ ENDEREÇO COPIADO COM SUCESSO!"
        feedback_copia.color = "#4ADE80"
        _mostrar_aviso(page, "Endereço copiado! Agora é só colar no Waze ou Google Maps.")

    btn_copiar = ft.FilledButton(
        content=ft.Row(
            [
                ft.Icon("copy", size=24, color="#0F172A"),
                ft.Text(
                    "COPIAR ENDEREÇO",
                    size=18,
                    weight=ft.FontWeight.BOLD,
                    color="#0F172A",
                ),
            ],
            alignment=ft.MainAxisAlignment.CENTER,
            spacing=10,
        ),
        bgcolor="#38BDF8",
        height=58,
        style=ft.ButtonStyle(
            shape=ft.RoundedRectangleBorder(radius=14),
        ),
        on_click=copiar_endereco,
    )

    card_resultado = ft.Container(
        content=ft.Column(
            [
                ft.Text(
                    "ENDEREÇO ENCONTRADO",
                    size=13,
                    weight=ft.FontWeight.BOLD,
                    color="#94A3B8",
                    text_align=ft.TextAlign.CENTER,
                ),
                txt_endereco,
                ft.Divider(height=8, color="#334155"),
                txt_cep,
                txt_coords,
                ft.Container(height=4),
                ft.Container(content=btn_copiar, width=float("inf")),
                feedback_copia,
            ],
            horizontal_alignment=ft.CrossAxisAlignment.CENTER,
            spacing=10,
        ),
        bgcolor="#1E293B",
        border=ft.Border.all(1.5, "#38BDF8"),
        border_radius=18,
        padding=ft.Padding.all(18),
    )

    campo_link = ft.TextField(
        label="Ou cole aqui o link/localização do WhatsApp",
        hint_text="Ex: https://maps.google.com/?q=-22.739,-45.591",
        text_size=16,
        border_color="#475569",
        focused_border_color="#38BDF8",
        bgcolor="#1E293B",
        color="#FFFFFF",
        multiline=True,
        min_lines=2,
        max_lines=4,
        border_radius=12,
    )

    def processar_texto_recebido(texto_entrada: str):
        if not texto_entrada or not texto_entrada.strip():
            return

        campo_link.value = texto_entrada.strip()
        loader.visible = True
        feedback_copia.value = ""
        status_text.value = "Buscando endereço e CEP..."
        status_text.color = "#38BDF8"
        page.update()

        def worker():
            try:
                coords = extrair_coordenadas_de_texto(texto_entrada)
                if not coords:
                    status_text.value = "❌ Não encontrei coordenadas nesse link."
                    status_text.color = "#F87171"
                    loader.visible = False
                    page.update()
                    return

                lat, lon = coords
                resultado = consultar_endereco_completo(lat, lon)

                endereco_atual["texto"] = resultado["endereco_completo"]
                txt_endereco.value = resultado["endereco_completo"]
                txt_cep.value = f"📮 CEP: {resultado['cep']}"
                txt_coords.value = f"Coordenadas: {lat:.6f}, {lon:.6f}"
                status_text.value = "✅ Endereço pronto! Toque no botão para copiar."
                status_text.color = "#4ADE80"
            except Exception as err:
                status_text.value = f"Erro ao consultar endereço: {err}"
                status_text.color = "#F87171"
            finally:
                loader.visible = False
                page.update()

        threading.Thread(target=worker, daemon=True).start()

    def ao_clicar_buscar(e):
        if not campo_link.value or not campo_link.value.strip():
            status_text.value = "Cole um link de localização primeiro."
            status_text.color = "#FBBF24"
            page.update()
            return
        processar_texto_recebido(campo_link.value)

    def colar_e_buscar(e):
        texto_clip = _get_clipboard_safe(page)
        if texto_clip:
            campo_link.value = texto_clip
            processar_texto_recebido(texto_clip)
        else:
            status_text.value = "Nada copiado na área de transferência ou cole manualmente no campo."
            status_text.color = "#FBBF24"
            page.update()

    btn_colar_buscar = ft.FilledButton(
        content=ft.Row(
            [
                ft.Icon("content_paste", size=22, color="#FFFFFF"),
                ft.Text(
                    "COLAR LINK E BUSCAR",
                    size=16,
                    weight=ft.FontWeight.BOLD,
                    color="#FFFFFF",
                ),
            ],
            alignment=ft.MainAxisAlignment.CENTER,
            spacing=10,
        ),
        bgcolor="#2563EB",
        height=54,
        style=ft.ButtonStyle(
            shape=ft.RoundedRectangleBorder(radius=14),
        ),
        on_click=colar_e_buscar,
    )

    btn_buscar = ft.OutlinedButton(
        content=ft.Text(
            "Buscar endereço do texto digitado",
            size=15,
            weight=ft.FontWeight.W_600,
            color="#E2E8F0",
        ),
        height=48,
        style=ft.ButtonStyle(
            side=ft.BorderSide(1.5, "#64748B"),
            shape=ft.RoundedRectangleBorder(radius=14),
        ),
        on_click=ao_clicar_buscar,
    )

    def on_route_change(e):
        if page.route and page.route != "/":
            rota_decodificada = unquote(page.route.lstrip("/"))
            if "http" in rota_decodificada or "geo:" in rota_decodificada or "," in rota_decodificada:
                processar_texto_recebido(rota_decodificada)

    page.on_route_change = on_route_change

    conteudo_rolavel = ft.Column(
        [
            titulo,
            subtitulo,
            ft.Row([loader], alignment=ft.MainAxisAlignment.CENTER),
            status_text,
            card_resultado,
            ft.Divider(height=12, color="#334155"),
            campo_link,
            ft.Container(content=btn_colar_buscar, width=float("inf")),
            ft.Container(content=btn_buscar, width=float("inf")),
            ft.Container(height=24),
        ],
        horizontal_alignment=ft.CrossAxisAlignment.CENTER,
        spacing=14,
        scroll=ft.ScrollMode.AUTO,
    )

    page.add(
        ft.SafeArea(
            content=ft.Container(
                content=conteudo_rolavel,
                padding=ft.Padding.symmetric(horizontal=16, vertical=16),
            ),
            expand=True,
        )
    )

    if page.route and page.route != "/":
        rota_ini = unquote(page.route.lstrip("/"))
        if "http" in rota_ini or "geo:" in rota_ini or "," in rota_ini:
            processar_texto_recebido(rota_ini)


if __name__ == "__main__":
    ft.run(main, assets_dir="assets")
