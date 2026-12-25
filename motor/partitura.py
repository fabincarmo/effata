"""Escreve o MusicXML (com as dúvidas coloridas) e lê de volta a versão corrigida."""
import functools, glob, os, re, shutil, subprocess, tempfile, zipfile
from pathlib import Path
from xml.sax.saxutils import escape
import xml.etree.ElementTree as ET
from .harmonia import soletrar, PT, quintas

LARANJA, VERMELHO = "#E07B00", "#D11F2A"
CERTO, DUVIDA = .8, .5
SEMI = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}
LETRA_PT = {"C": "Dó", "D": "Ré", "E": "Mi", "F": "Fá", "G": "Sol", "A": "Lá", "B": "Si"}
ALT_PT = {-2: "𝄫", -1: "♭", 0: "", 1: "♯", 2: "𝄪"}
FIGURAS = {1: ("16th", 0), 2: ("eighth", 0), 3: ("eighth", 1), 4: ("quarter", 0), 6: ("quarter", 1),
           8: ("half", 0), 12: ("half", 1), 16: ("whole", 0), 24: ("whole", 1)}
ACORDE_XML = {"": "major", "m": "minor", "7": "dominant", "m7": "minor-seventh", "7M": "major-seventh",
              "4": "suspended-fourth", "°": "diminished", "m7(b5)": "half-diminished"}


def cor(certeza):
    return "" if certeza >= CERTO else LARANJA if certeza >= DUVIDA else VERMELHO


def nome_nota(midi, q, oitava=False):
    l, a, o = soletrar(midi, q)
    return LETRA_PT[l] + ALT_PT[a] + (str(o) if oitava else "")


def partir(pos, dur, compasso, batida):
    """Divide a duração (em semicolcheias) em figuras legíveis dentro do compasso."""
    saida = []
    while dur:
        resto_c = compasso - pos % compasso
        resto_b = batida - pos % batida
        cabe = min(dur, resto_c)
        if cabe == compasso and compasso in FIGURAS:
            f = cabe
        elif pos % batida == 0 and cabe >= batida:
            if batida == 6:            # compasso composto
                f = max((k for k in (6, 12, 24) if k <= cabe), default=6)
            else:
                f = max(k for k in FIGURAS if k <= cabe and (k % batida == 0 or k == batida * 3 // 2 and k == cabe))
            if compasso == 16 and pos % 16 == 4 and f > 8:
                f = 8 if cabe < 12 else 12
        elif cabe <= resto_b:
            f = max(k for k in FIGURAS if k <= cabe)
        elif batida == 4 and pos % 4 == 2 and cabe >= 4 and (pos % 16) != 6:
            f = 6 if cabe == 6 and pos % 8 == 2 else 4   # colcheia, semínima, colcheia
        else:
            f = max(k for k in FIGURAS if k <= resto_b)
        saida.append((pos, f))
        pos += f
        dur -= f
    return saida


def _feixes(ev, batida):
    """ev: [(pos, fig, é nota)] do compasso -> {índice: [(nível, tipo)]}."""
    grupos, atual = [], []
    for i, (pos, fig, nota) in enumerate(ev):
        curta = nota and fig < 4
        if atual and (not curta or pos // batida != ev[atual[0]][0] // batida):
            grupos.append(atual); atual = []
        if curta:
            atual.append(i)
    grupos.append(atual)
    r = {}
    for g in grupos:
        if len(g) < 2:
            continue
        for k, i in enumerate(g):
            r[i] = [(1, "begin" if k == 0 else "end" if k == len(g) - 1 else "continue")]
            if ev[i][1] == 1:
                e, d = k > 0 and ev[g[k - 1]][1] == 1, k + 1 < len(g) and ev[g[k + 1]][1] == 1
                r[i].append((2, "continue" if e and d else "begin" if d else "end" if e else
                             "backward hook" if k else "forward hook"))
    return r


def escrever(arq, titulo, subtitulo, grade, tons, vozes, info, acordes, melodia=None, comeco=0, compassos=None):
    """vozes: listas de NotaVoz (células). acordes: [(célula, (tônica, tipo))]. comeco: 1ª célula escrita."""
    e = 1 if round(grade.quartos * 4) == 1 else round(grade.quartos * 4)   # semicolcheias por célula
    comp = grade.celulas_compasso * e
    bat = grade.divisoes * e
    tons = list(tons[:compassos]) + [tons[-1]] * max(0, compassos - len(tons))
    total = compassos * comp
    x = ['<?xml version="1.0" encoding="UTF-8"?>',
         '<!DOCTYPE score-partwise PUBLIC "-//Recordare//DTD MusicXML 4.0 Partwise//EN" "http://www.musicxml.org/dtds/partwise.dtd">',
         '<score-partwise version="4.0">', f"<work><work-title>{escape(titulo)}</work-title></work>",
         "<identification><creator type=\"arranger\">Tirado de ouvido</creator><encoding><software>Effatá</software></encoding></identification>",
         '<part-list><part-group number="1" type="start"><group-symbol>bracket</group-symbol><group-barline>no</group-barline></part-group>']
    for i, v in enumerate(info, 1):
        x.append(f'<score-part id="P{i}"><part-name>{v["nome"]}</part-name><part-abbreviation>{v["abrev"]}</part-abbreviation>'
                 f'<score-instrument id="P{i}-I1"><instrument-name>Voz</instrument-name><instrument-sound>voice.vocals</instrument-sound></score-instrument>'
                 f'<midi-instrument id="P{i}-I1"><midi-channel>{i}</midi-channel><midi-program>53</midi-program></midi-instrument></score-part>')
    x.append('<part-group number="1" type="stop"/></part-list>')
    composto = bat == 6
    bpm = grade.bpm
    for i, (v, notas) in enumerate(zip(info, vozes), 1):
        ev = []           # (pos, dur, nota ou None)
        p = 0
        for n in notas:
            a, b = (n.ini - comeco) * e, (n.fim - comeco) * e
            a, b = max(a, 0), min(b, total)
            if b <= a:
                continue
            if a > p:
                ev.append((p, a - p, None))
            ev.append((a, b - a, n))
            p = b
        if p < total:
            ev.append((p, total - p, None))
        figs = [[] for _ in range(compassos)]
        for a, d, n in ev:
            pedacos = []
            if n is None:              # pausas não atravessam a batida, e compasso vazio leva pausa inteira
                while d:
                    m = min(d, comp - a % comp)
                    pedacos += [(a, comp)] if m == comp else partir(a, m, comp, bat)
                    a += m; d -= m
            else:
                pedacos = partir(a, d, comp, bat)
            for k, (pos, f) in enumerate(pedacos):
                figs[pos // comp].append((pos % comp, f, n, k > 0 and n is not None, n is not None and k + 1 < len(pedacos)))
        x.append(f'<part id="P{i}">')
        for m in range(compassos):
            x.append(f'<measure number="{m + 1}">')
            tom, q = tons[m], quintas(tons[m])
            if m and tom != tons[m - 1] and q != quintas(tons[m - 1]):
                x.append(f'<attributes><key><fifths>{q}</fifths><mode>{"major" if tom[1] == "maior" else "minor"}</mode></key></attributes>')
            if m == 0:
                s, l, o = v["clave"]
                x.append(f'<attributes><divisions>4</divisions><key><fifths>{q}</fifths><mode>{"major" if tom[1] == "maior" else "minor"}</mode></key>'
                         f'<time><beats>{grade.formula[0]}</beats><beat-type>{grade.formula[1]}</beat-type></time>'
                         f'<clef><sign>{s}</sign><line>{l}</line>{f"<clef-octave-change>{o}</clef-octave-change>" if o else ""}</clef></attributes>')
                if i == 1:
                    fig = "<beat-unit>quarter</beat-unit>" + ("<beat-unit-dot/>" if composto else "")
                    if grade.formula[1] == 2:
                        fig = "<beat-unit>half</beat-unit>"
                    if grade.formula[1] == 8 and not composto:
                        fig = "<beat-unit>eighth</beat-unit>"
                    x.append(f'<direction placement="above"><direction-type><metronome>{fig}<per-minute>{round(bpm)}</per-minute></metronome></direction-type>'
                             f'<sound tempo="{bpm * bat / 4:.2f}"/></direction>')
                    if subtitulo:
                        x.append(f'<direction placement="above"><direction-type><words font-size="9" font-style="italic">{escape(subtitulo)}</words></direction-type></direction>')
                if melodia == i - 1:
                    x.append('<direction placement="above"><direction-type><words font-size="9" font-style="italic">melodia principal</words></direction-type></direction>')
            fx = _feixes([(a, f, n is not None) for a, f, n, _, _ in figs[m]], bat)
            cifras = [(c * e - comeco * e - m * comp, ac) for c, ac in acordes] if i == 1 else []
            vigente = {l: (1 if i_ < q else 0) if q > 0 else (-1 if i_ < -q else 0)
                       for i_, l in enumerate("FCGDAEB" if q >= 0 else "BEADGCF")}
            escrito = {}
            for k, (a, f, n, vem, vai) in enumerate(figs[m]):
                for pc, ac in cifras:
                    if a <= pc < a + f and ac:
                        x.append(_cifra(ac, q, pc - a))
                if n is None:
                    x.append(f'<note><rest{" measure=" + chr(34) + "yes" + chr(34) if f == comp else ""}/><duration>{f}</duration><voice>1</voice>'
                             + ("" if f == comp else _tipo(f)) + "</note>")
                    continue
                c = "" if n.travada else cor(n.certeza)
                if c == VERMELHO and not vem and n.outra:
                    x.append(f'<direction placement="above"><direction-type><words font-size="8" color="{VERMELHO}">{nome_nota(n.outra, q)}?</words></direction-type></direction>')
                l, al, o = soletrar(n.midi, q)
                ac_txt = ""
                if al != escrito.get((l, o), vigente[l]) and not vem:
                    ac_txt = "<accidental>" + {-2: "flat-flat", -1: "flat", 0: "natural", 1: "sharp", 2: "double-sharp"}[al] + "</accidental>"
                    escrito[(l, o)] = al
                x.append(f'<note{f" color={chr(34)}{c}{chr(34)}" if c else ""}><pitch><step>{l}</step>{f"<alter>{al}</alter>" if al else ""}<octave>{o}</octave></pitch>'
                         f'<duration>{f}</duration>'
                         + ('<tie type="stop"/>' if vem else "") + ('<tie type="start"/>' if vai else "")
                         + "<voice>1</voice>" + _tipo(f) + ac_txt
                         + (f'<notehead color="{c}">normal</notehead>' if c else "")
                         + "".join(f'<beam number="{nb}">{t}</beam>' for nb, t in fx.get(k, []))
                         + ("<notations>" + ('<tied type="stop"/>' if vem else "") + ('<tied type="start"/>' if vai else "") + "</notations>" if vem or vai else "")
                         + "</note>")
            if m == compassos - 1:
                x.append('<barline location="right"><bar-style>light-heavy</bar-style></barline>')
            x.append("</measure>")
        x.append("</part>")
    x.append("</score-partwise>")
    Path(arq).write_text("\n".join(x), encoding="utf-8")


def _tipo(f):
    if f not in FIGURAS:
        return ""
    t, p = FIGURAS[f]
    return f"<type>{t}</type>" + "<dot/>" * p


def _cifra(ac, q, desloc):
    l, a, _ = soletrar(60 + ac[0], q)
    texto = {"7M": "7M", "4": "4", "°": "°"}.get(ac[1], ac[1])
    b = ""
    if ac[2] is not None:
        # a nota do baixo é escrita pelo acorde: terça de D é Fá#, nunca Solb
        grau = {3: 2, 4: 2, 5: 3, 6: 4, 7: 4, 10: 6, 11: 6}[(ac[2] - ac[0]) % 12]
        bl = "CDEFGAB"[("CDEFGAB".index(l) + grau) % 7]
        ba = (ac[2] - SEMI[bl] + 6) % 12 - 6
        b = f"<bass><bass-step>{bl}</bass-step>{f'<bass-alter>{ba}</bass-alter>' if ba else ''}</bass>"
    return (f'<harmony><root><root-step>{l}</root-step>{f"<root-alter>{a}</root-alter>" if a else ""}</root>'
            f'<kind text="{texto}">{ACORDE_XML[ac[1]]}</kind>{b}{f"<offset>{desloc}</offset>" if desloc else ""}</harmony>')


# ------------------------------------------------------------------ leitura

def achar_musescore(config=""):
    if config:
        return [os.path.expanduser(config)]
    for n in ("mscore", "musescore", "musescore4", "mscore4", "mscore4portable", "MuseScore4", "MuseScore", "musescore3", "mscore3"):
        if shutil.which(n):
            return [shutil.which(n)]
    casa = os.path.expanduser("~")
    for pasta in ("", "Applications", "Aplicativos", "AppImages", "Downloads", ".local/bin", "bin", "Desktop"):
        achados = sorted(glob.glob(os.path.join(casa, pasta, "[Mm]use[Ss]core*.AppImage")))
        if achados:
            os.chmod(achados[-1], os.stat(achados[-1]).st_mode | 0o100)
            return [achados[-1]]
    if shutil.which("flatpak") and subprocess.run(["flatpak", "info", "org.musescore.MuseScore"], capture_output=True).returncode == 0:
        return ["flatpak", "run", "--filesystem=home", "org.musescore.MuseScore"]
    return None


def ambiente_musescore():
    """O MuseScore precisa de tela; sem uma (servidor, ssh), ele desenha na memória."""
    env = dict(os.environ)
    if not (env.get("DISPLAY") or env.get("WAYLAND_DISPLAY")):
        env["QT_QPA_PLATFORM"] = "offscreen"
    return env


def ler_xml(caminho, musescore=""):
    caminho = Path(caminho)
    ext = caminho.suffix.lower()
    if ext in (".mscz", ".mscx"):
        cmd = achar_musescore(musescore)
        if not cmd:
            raise SystemExit("Não encontrei o MuseScore. No MuseScore, use Arquivo > Exportar > MusicXML e salve como "
                             "corrigida.musicxml, ou informe o caminho do programa em config.toml.")
        with tempfile.TemporaryDirectory(dir=os.path.expanduser("~"), prefix="coral-") as d:
            saida = Path(d) / "x.musicxml"
            r = subprocess.run([*cmd, "-o", str(saida), str(caminho.resolve())], capture_output=True, text=True, env=ambiente_musescore())
            if not saida.exists():
                raise SystemExit("O MuseScore não conseguiu converter o arquivo. Exporte como MusicXML pelo próprio "
                                 "MuseScore e salve como corrigida.musicxml.\n" + r.stderr[-500:])
            return saida.read_bytes()
    if ext == ".mxl":
        with zipfile.ZipFile(caminho) as z:
            raiz = ET.fromstring(z.read("META-INF/container.xml"))
            return z.read(next(e.get("full-path") for e in raiz.iter() if e.tag.endswith("rootfile")))
    return caminho.read_bytes()


def ler_notas(caminho, musescore=""):
    """Partitura corrigida -> [(nome, [(início, fim, midi, cor)])] por parte, em semínimas."""
    raiz = ET.fromstring(ler_xml(caminho, musescore))
    nomes = {p.get("id"): (p.findtext("part-name") or "").strip() for p in raiz.iter("score-part")}
    partes = []
    for parte in raiz.findall("part"):
        t, div, notas, abertas = 0.0, 1, [], {}
        for m in parte.findall("measure"):
            ini = t
            maior = t
            ult = t
            for e in m:
                if e.tag == "attributes" and e.findtext("divisions"):
                    div = int(e.findtext("divisions"))
                elif e.tag in ("backup", "forward"):
                    d = float(e.findtext("duration")) / div
                    t += d if e.tag == "forward" else -d
                elif e.tag == "note" and e.find("grace") is None:
                    d = float(e.findtext("duration")) / div
                    a = t
                    if e.find("chord") is not None:
                        a = ult
                    else:
                        t += d
                        ult = a
                    p = e.find("pitch")
                    if p is not None:
                        midi = 12 * (int(p.findtext("octave")) + 1) + SEMI[p.findtext("step")] + round(float(p.findtext("alter") or 0))
                        cab = e.find("notehead")
                        c = (e.get("color") or (cab.get("color") if cab is not None else "") or "").upper()
                        c = "" if c in ("", "#000000", "#FF000000") else c
                        liga = {k.get("type") for k in e.findall("tie")}
                        if "stop" in liga and midi in abertas:
                            k = abertas[midi]
                            notas[k] = (notas[k][0], a + d, midi, notas[k][3])
                        else:
                            notas.append((a, a + d, midi, c))
                            k = len(notas) - 1
                        if "start" in liga:
                            abertas[midi] = k
                        else:
                            abertas.pop(midi, None)
                maior = max(maior, t)
            t = maior
        partes.append((nomes.get(parte.get("id"), ""), sorted(notas)))
    return partes
