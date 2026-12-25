"""O caminho completo: áudio -> partitura."""
import hashlib, json, os, subprocess, time
from pathlib import Path
import numpy as np
import soundfile as sf
from . import audio, basicpitch, conferir, contar, harmonia, midi, pdf, partitura, ritmo, votar, vozes as vz
from .votar import BASE, NN, PAUSA, NotaVoz

RAIZ = Path(__file__).resolve().parent.parent
AMBIENTES = Path(os.environ.get("EFFATA_AMBIENTES") or Path.home() / ".local/share/effata")
BP_MODELO = Path(os.environ.get("EFFATA_BASICPITCH") or Path.home() / ".cache/effata/basic-pitch.onnx")
SR = 44100


def ambiente(nome):
    p = AMBIENTES / nome / "bin/python"
    return p if p.exists() else None


def rodar(amb, ajudante, args, log):
    """Roda um ajudante no ambiente dele. Devolve "" se deu certo, ou o motivo."""
    py = ambiente(amb)
    if not py:
        return "não está instalado (rode bash instalar.sh)"
    env = {**os.environ, "PYTHONWARNINGS": "ignore", "TQDM_DISABLE": "1", "HF_HUB_DISABLE_TELEMETRY": "1",
           "PYTORCH_CUDA_ALLOC_CONF": "expandable_segments:True"}
    t = time.time()
    with open(log, "w") as f:
        r = subprocess.run([str(py), str(RAIZ / "ajudantes" / ajudante), *map(str, args)], stderr=f, env=env)
    if r.returncode == 0:
        arq = Path(log).parent / "tempos.json"
        d = json.loads(arq.read_text()) if arq.exists() else {}
        d[ajudante[:-3]] = round(time.time() - t)
        arq.write_text(json.dumps(d))
        return ""
    linhas = [l.strip() for l in Path(log).read_text(errors="replace").splitlines() if l.strip()]
    return (linhas[-1][:400] if linhas else f"erro {r.returncode}") + f" (detalhes em {log})"


def _feito(marca, chave, arquivos):
    try:
        return json.loads(marca.read_text()) == chave and all(a.exists() for a in arquivos)
    except Exception:
        return False


def _hash(arq):
    s = arq.stat()
    return hashlib.sha1(f"{arq.resolve()}|{s.st_size}|{s.st_mtime_ns}".encode()).hexdigest()[:12]


def _rolo_notas(notas, tempos, fator):
    r = np.zeros((len(tempos), NN))
    for a, b, p in notas:
        if BASE <= p < BASE + NN:
            r[(tempos >= a / fator) & (tempos < b / fator), p - BASE] = 1
    return r


def _rolos_f0(f0, t, tempos, fator):
    """Uma trilha de altura por cantor -> cantores x quadros x 88."""
    i = np.clip(np.searchsorted(t / fator, tempos), 0, len(t) - 1)
    s = np.zeros((len(f0), len(tempos), NN))
    for k, f in enumerate(f0):
        g = f[i]
        ok = g > 0
        p = np.round(69 + 12 * np.log2(np.where(ok, g, 440) / 440)).astype(int) - BASE
        ok &= (p >= 0) & (p < NN) & (tempos <= t[-1] / fator + .05)
        s[k][np.nonzero(ok)[0], p[ok]] = 1
    return s


def _altura_principal(arq, tempos, fator, cheio):
    """Altura da voz principal isolada (uma nota por vez, bem mais confiável)."""
    import librosa
    x, sr = audio.ler(arq, 16000, mono=True)
    v, _ = audio.ler(cheio, 16000, mono=True)
    if np.sqrt(np.mean(x ** 2)) < .08 * np.sqrt(np.mean(v ** 2)):
        return None
    f, _, prob = librosa.pyin(x, fmin=65, fmax=1050, sr=sr, frame_length=1024, hop_length=256)
    e = librosa.feature.rms(y=x, frame_length=1024, hop_length=256)[0][:len(f)]
    f = np.where((prob > .4) & (e > .05 * e.max()), np.nan_to_num(f), 0)
    return _rolos_f0(f[None], np.arange(len(f)) * 256 / sr, tempos, fator)[0]


def articulacao(arq, soma_ataques):
    """Quanto cada instante parece começo de sílaba (0 a 1): consoantes no espectro + ataques do Basic Pitch."""
    import librosa
    from scipy.ndimage import median_filter, maximum_filter1d
    x, sr = audio.ler(arq, basicpitch.SR, mono=True)
    m = librosa.power_to_db(librosa.feature.melspectrogram(y=x, sr=sr, n_fft=1024, hop_length=256, n_mels=96, fmax=9000), top_db=60)
    f = np.maximum(0, m[:, 3:] - m[:, :-3]).mean(0)
    f = np.concatenate([[0, 0], f])
    n = min(len(f), len(soma_ataques))
    f, s = f[:n], soma_ataques[:n]
    rf = f / (median_filter(f, 51) + 1)
    rs = s / (median_filter(s, 51) + 1)
    z = 2.2 * (rf - 1.15) + 9 * (rs - 1.10)
    g = 1 / (1 + np.exp(-np.clip(z, -20, 20)))
    g = np.where(g >= maximum_filter1d(g, 9), g, 0)      # só os picos
    return np.pad(g, (0, len(soma_ataques) - n))


def ouvir(trab, aj, cfg):
    """Separa e passa pelos três ouvidos. Guarda tudo em trab para não repetir."""
    trecho = trab / "trecho.wav"
    chave = {"a": _hash(aj["arquivo"]), "de": aj["de"], "ate": aj["ate"], "vocal": aj["so_vocal"], "s": cfg["separar"]}
    chave_bp = {**chave, "versao": 2}
    alvos = [trab / "vocal.wav", trab / "vocal_cheio.wav"]
    if not _feito(trab / "separar.json", chave, alvos + [trecho]):
        # corta primeiro: se o trecho pedido não existir, o trabalho anterior continua guardado
        novo = trab / "novo.wav"
        audio.cortar(aj["arquivo"], novo, aj["de"], aj["ate"], SR)
        for a in trab.glob("*"):
            if a != novo:
                a.unlink()
        novo.rename(trecho)
        audio.cortar(aj["arquivo"], trab / "contexto.wav", max(0, aj["de"] - 15), None if aj["ate"] is None else aj["ate"] + 15, SR)
        s = cfg["separar"]
        if aj["so_vocal"] and not (s["tirar_reverberacao"] or s["separar_principal"]) or (aj["so_vocal"] and not ambiente("separar")):
            x, _ = audio.ler(trecho)
            for a in alvos:
                sf.write(str(a), x, SR, subtype="FLOAT")
        else:
            erro = rodar("separar", "separar.py", [trecho, trab, int(aj["so_vocal"]), int(s["tirar_reverberacao"]),
                         int(s["separar_principal"]), s["modelo_vocal"], s["modelo_reverberacao"], s["modelo_principal"]], trab / "separar.log")
            if erro:
                raise SystemExit("A separação do vocal falhou: " + erro)
        (trab / "separar.json").write_text(json.dumps(chave))

    vocal = trab / "vocal.wav"
    apoio = trab / "apoio.wav" if (trab / "apoio.wav").exists() else None
    if not _feito(trab / "bp.json", chave_bp, [trab / "bp.npz"]):
        print("  Basic Pitch...", flush=True)
        fator, d = 1.0, {}
        x, _ = audio.ler(vocal, basicpitch.SR, mono=True)
        n, o, c, ganho = basicpitch.ouvir_reforcado(x, BP_MODELO)
        desvio = harmonia.desvio_afinacao(c)
        if abs(desvio) > .15:
            # gravação fora do lá 440: toca um pouco mais rápido ou devagar para os ouvidos
            import librosa
            fator = 2 ** (desvio / 12)
            for nome in ("vocal", "apoio", "principal"):
                a = trab / f"{nome}.wav"
                if a.exists():
                    y, _ = audio.ler(a)
                    y = librosa.resample(y.T, orig_sr=SR, target_sr=SR * fator, res_type="soxr_hq", scale=False).T
                    sf.write(str(trab / f"{nome}_afinado.wav"), y, SR, subtype="FLOAT")
            x, _ = audio.ler(trab / "vocal_afinado.wav", basicpitch.SR, mono=True)
            n, o, c, ganho = basicpitch.ouvir_reforcado(x, BP_MODELO)
        d.update(n=n, o=o, fator=fator, desvio=desvio, ganho=ganho,
                 g=articulacao(trab / ("vocal_afinado.wav" if fator != 1 else "vocal.wav"), o.sum(1)))
        if apoio:
            y, _ = audio.ler(trab / ("apoio_afinado.wav" if fator != 1 else "apoio.wav"), basicpitch.SR, mono=True)
            d["n2"], d["o2"], _, _ = basicpitch.ouvir_reforcado(y, BP_MODELO)
        np.savez(trab / "bp.npz", **d)
        (trab / "bp.json").write_text(json.dumps(chave_bp))
    bp = dict(np.load(trab / "bp.npz"))
    af = "_afinado" if float(bp["fator"]) != 1 else ""
    audios = [trab / f"vocal{af}.wav"] + ([trab / f"apoio{af}.wav"] if apoio else [])
    faltou = {}

    o = cfg["ouvidos"]
    ck = {**chave, "m": o["modelo_muscriptor"], "f": float(bp["fator"])}
    if aj.get("midi"):
        m = Path(aj["midi"])
        cm = {**ck, "midi": _hash(m)}
        if not _feito(trab / "mus_ok.json", cm, [trab / "mus.json"]):
            r = midi.ler(m)
            f = float(bp["fator"])
            soma, casou = midi.encaixar(r["notas"], bp["n"], basicpitch.FPS * f, aj["de"])
            print(f"  MuScriptor: usando {m.name}, {len(r['notas'])} notas" + ("" if casou > .25 else
                  ". ATENÇÃO: ele quase não combina com o áudio; confira se é da mesma música"), flush=True)
            notas = [[(a + soma) * f, (b + soma) * f, p] for a, b, p in r["notas"] if b + soma > 0]
            (trab / "mus.json").write_text(json.dumps({"modelo": m.name, "notas": [notas] * len(audios)}))
            (trab / "mus_pulso.json").write_text(json.dumps({k: [t + soma for t in r[k]] for k in ("batidas", "fortes")}))
            (trab / "mus_ok.json").write_text(json.dumps(cm))
    elif not o["muscriptor"]:
        faltou["MuScriptor"] = "desligado em config.toml"
    elif not _feito(trab / "mus_ok.json", ck, [trab / "mus.json"]):
        erro = rodar("muscriptor", "muscriptor_notas.py", [o["modelo_muscriptor"], trab / "mus.json", *audios], trab / "muscriptor.log")
        if erro:
            faltou["MuScriptor"] = erro
        else:
            (trab / "mus_ok.json").write_text(json.dumps(ck))
    if not o["vespa"]:
        faltou["VESPA"] = "desligado em config.toml"
    elif not _feito(trab / "vespa_ok.json", ck, [trab / f"vespa{i}.npz" for i in range(len(audios))]):
        erro = rodar("vespa", "vespa_vozes.py", [trab / "vespa", *audios], trab / "vespa.log")
        if erro:
            faltou["VESPA"] = erro
        else:
            (trab / "vespa_ok.json").write_text(json.dumps(ck))
    for k, v in faltou.items():
        if "desligado" not in v:
            print(f"\n  ATENÇÃO: o {k} ficou de fora: {v}\n  Sigo com os outros ouvidos, mas o acerto cai.\n", flush=True)
    return bp, faltou


def opinioes(trab, bp, faltou, bordas):
    """Placar conjunto (células x 88), apoio de cada ouvido, ataques, trilha de cada cantor e voz principal."""
    fator = float(bp["fator"])
    tempos = np.arange(len(bp["n"])) / basicpitch.FPS / fator
    cel = lambda r: votar.por_celula(r, tempos, bordas)
    tem2 = "n2" in bp
    princ = None
    if (trab / "principal.wav").exists():
        cam = trab / "principal_rolo.npy"
        if cam.exists() and cam.stat().st_mtime > (trab / "bp.npz").stat().st_mtime:
            princ = np.load(cam)
        else:
            princ = _altura_principal(trab / f"principal{'_afinado' if fator != 1 else ''}.wav", tempos, fator,
                                      trab / f"vocal{'_afinado' if fator != 1 else ''}.wav")
            np.save(cam, princ if princ is not None else np.zeros((0, NN)))
        if princ is not None and not len(princ):
            princ = None
    lider = princ if princ is not None else 0

    def juntar(todas, separadas):
        """Metade ouvindo todas as vozes juntas, metade ouvindo principal e apoio em separado."""
        return todas if separadas is None else .55 * todas + .45 * np.maximum(separadas, lider)

    partes, apoio, cantores = [], {}, None
    n1 = cel(bp["n"])
    p = votar.placar_basicpitch(n1)
    if tem2:
        m = min(len(bp["n"]), len(bp["n2"]))
        s = np.zeros_like(bp["n"]); s[:m] = bp["n2"][:m]
        s = cel(np.maximum(s, .75 * lider))
        p = .55 * p + .45 * votar.placar_basicpitch(s)
        n1 = np.maximum(n1, s)
    partes.append(p)
    apoio["Basic Pitch"] = (n1 > .3) * 1.0
    atq = bp["o"].copy()
    if "MuScriptor" not in faltou:
        notas = json.loads((trab / "mus.json").read_text())["notas"]
        r = [_rolo_notas(q, tempos, fator) for q in notas]
        rolo = cel(np.clip(juntar(r[0], r[1] if len(r) > 1 else None), 0, 1))
        partes.append(votar.placar_notas(rolo)); apoio["MuScriptor"] = rolo
        for a, _, q in notas[0]:
            i = int(np.searchsorted(tempos, a / fator))
            if i < len(atq) and BASE <= q < BASE + NN:
                atq[i, q - BASE] = min(1, atq[i, q - BASE] + .3)
    if "VESPA" not in faltou:
        r = []
        for i in range(2 if (trab / "vespa1.npz").exists() and tem2 else 1):
            z = np.load(trab / f"vespa{i}.npz")
            sa, sb = (_rolos_f0(z["f0_" + k], z["t_" + k], tempos, fator) for k in "ab")
            if i == 0:
                cantores = [cel(s) for s in sa]
            r.append((sa.max(0) + sb.max(0)) / 2)
        rolo = cel(np.clip(juntar(r[0], r[1] if len(r) > 1 else None), 0, 1))
        partes.append(votar.placar_notas(rolo)); apoio["VESPA"] = rolo
    if len(partes) > 1:
        partes[0] = np.maximum(partes[0], votar.PESO["veto"])
    placar = sum(partes) * {1: 1.0, 2: .8, 3: .68}[len(partes)]
    # ataques: o maior dentro de cada célula, com uma folga antes da borda
    ata = np.zeros_like(placar)
    q = np.searchsorted(bordas, tempos + .03, side="right") - 1
    ok = (q >= 0) & (q < len(placar))
    np.maximum.at(ata, q[ok], atq[:len(tempos)][ok])
    geral = np.zeros(len(placar))
    np.maximum.at(geral, q[ok], bp["g"][:len(tempos)][ok])
    # onde não há som de voz, não há nota
    dur = tempos[-1]
    fora = (bordas[1:] <= .02) | (bordas[:-1] >= dur - .02)
    placar[fora] = -3
    return placar, apoio, (ata, geral), cantores, (cel(princ) if princ is not None else None)


def contar_vozes(trab, bp, usa_mus=False):
    """(partes com o número de vozes, total sugerido, curva por 0,1 s)."""
    f = float(bp["fator"])
    ativ = bp["n"]
    if usa_mus and (trab / "mus.json").exists():
        t = np.arange(len(ativ)) / basicpitch.FPS / f
        ativ = _rolo_notas(json.loads((trab / "mus.json").read_text())["notas"][0], t, f)
    k, classes = contar.por_instante(ativ, basicpitch.FPS * f, puro=ativ is not bp["n"])
    ps = contar.partes(k, classes)
    return ps, contar.total(ps), contar.curva(k)


def cromas(trab, grade, placar):
    """Croma por batida: do instrumental, se houver, e das vozes."""
    import librosa
    nb = len(grade.batidas) - 1
    v = np.zeros((nb, 12)); b = np.zeros((nb, 12))
    pos = 1 / (1 + np.exp(-2 * placar)) * (placar > 0)
    for k in range(nb):
        fat = pos[k * grade.divisoes:(k + 1) * grade.divisoes].mean(0)
        for p in np.nonzero(fat > .1)[0]:
            v[k, (p + BASE) % 12] += fat[p]
        soa = np.nonzero(fat > .3)[0]
        if len(soa):
            b[k, (soa[0] + BASE) % 12] = 1
    inst = trab / "instrumental.wav"
    if not inst.exists():
        return v, b, None
    x, sr = audio.ler(inst, 22050, mono=True)
    if np.sqrt(np.mean(x ** 2)) < 1e-3:
        return v, b, None
    # percussão atrapalha; a afinação da banda acompanha a gravação
    h = librosa.effects.harmonic(x, margin=2.0)
    cq = np.abs(librosa.cqt(h, sr=sr, hop_length=512, fmin=librosa.note_to_hz("C1"), n_bins=84, bins_per_octave=12,
                            tuning=librosa.estimate_tuning(y=h, sr=sr)))
    dobra = lambda m: m[:len(m) // 12 * 12].reshape(-1, 12, m.shape[1]).sum(0)      # linhas: dó, dó#...
    c = dobra(cq[24:])                       # acordes: de dó 3 para cima
    c = c / (c.max(0, keepdims=True) + 1e-9)
    # baixo: dó 1 a si 2. Cada nota perde o que é só harmônico da oitava de baixo
    g = dobra(np.vstack([cq[:12], np.maximum(0, cq[12:24] - .5 * cq[:12])]))
    q = np.clip((grade.batidas * sr / 512).astype(int), 0, c.shape[1])
    ci = np.array([c[:, q[k]:q[k + 1]].mean(1) if q[k + 1] > q[k] else np.zeros(12) for k in range(nb)])
    gi = np.array([g[:, q[k]:q[k + 1]].mean(1) if q[k + 1] > q[k] else np.zeros(12) for k in range(nb)])
    nv = v / (v.max(1, keepdims=True) + 1e-9)
    return ci + nv, gi, ci


def decidir(trab, aj, ouvidos, grade, travas=None):
    """Votação completa sobre uma grade pronta."""
    bp, faltou = ouvidos
    bordas = grade.bordas
    placar, apoio, ata, cantores, princ = opinioes(trab, bp, faltou, bordas)
    n, formacao = vz.ler_vozes(aj["vozes"])
    if not (placar > 0).any():
        raise SystemExit("Não achei notas cantadas neste trecho.")
    partes, sugerido, cv = contar_vozes(trab, bp, "MuScriptor" not in faltou)
    n = n or sugerido
    meio = (bordas[:-1] + bordas[1:]) / 2
    # onde só há solo, as outras pautas podem descansar
    alvo = np.clip(cv[np.clip((meio / contar.HOP).astype(int), 0, len(cv) - 1)], 1, n)
    blocos = [(int(np.searchsorted(meio, a)), int(np.searchsorted(meio, z)), min(q, n), d) for a, z, q, d in partes]
    larg = np.diff(bordas)
    div = grade.divisoes
    ps = np.arange(len(placar)) % div
    # mudar de nota custa menos no começo da batida, mais nas divisões pequenas
    peso = np.where(ps == 0, .75, np.where(ps % max(1, div // (3 if div in (3, 6) else 2)) == 0, .95, 1.35))
    dur = np.clip(larg / .125, .4, 3)
    croma, baixo, inst = cromas(trab, grade, placar)
    informado = harmonia.ler_tom(aj["tom"]) if aj["tom"] else None
    por = grade.por_compasso
    cc = croma[:len(croma) // por * por].reshape(-1, por, 12).sum(1) + .5 * baixo[:len(baixo) // por * por].reshape(-1, por, 12).sum(1)
    if aj.get("tom_unico") and informado:
        tons = [informado] * len(cc)
    else:
        tons = harmonia.achar_tons(cc, informado)
    folga = 1.0 if informado else harmonia.achar_tom(cc.sum(0))[2]
    esc_comp = np.array([harmonia.escala(t) for t in tons])
    ajuste = np.zeros_like(placar)
    pc = (np.arange(NN) + BASE) % 12
    ajuste += votar.PESO["escala"] * (np.repeat(esc_comp, por * div, 0)[:, pc] - 1)
    if inst is not None:
        g = inst / (inst.max(1, keepdims=True) + 1e-9)
        ajuste += votar.PESO["acorde"] * (np.repeat(g, div, 0)[:, pc] - .5)
    P2 = placar + ajuste
    tr = travas(n) if travas else None
    cam = votar.decodificar(P2, n, peso, dur, travas=tr, alvo=alvo)
    bon = [a + b for a, b in zip(votar.bonus_vozes(cam, n, cantores), votar.pautas_fixas(cam, blocos, n))]
    cam = votar.decodificar(P2, n, peso, dur, bonus=bon, travas=tr, alvo=alvo)
    notas = vz.em_notas(cam, ata, float(np.median(larg)))
    vz.alisar(notas, grade.celulas_compasso, div, float(np.median(larg)))
    vz.avaliar(notas, P2, apoio)
    info = vz.nomear(notas, formacao)
    melodia = None
    if princ is not None:
        ac = [sum(princ[c, x.midi - BASE] * larg[c] for x in v for c in range(x.ini, x.fim)) for v in notas]
        if max(ac) > .35 * princ.max(1).dot(larg):
            melodia = int(np.argmax(ac))
    # acordes por batida, escritos só quando mudam
    passo = 1 if grade.por_compasso <= 4 and grade.bpm < 110 else 2 if grade.por_compasso % 2 == 0 else 1
    nb = len(croma) // passo * passo
    soma = lambda a: a[:nb].reshape(-1, passo, 12).sum(1)
    ach = harmonia.achar_acordes(soma(croma), soma(baixo), np.repeat(esc_comp, por, 0)[:nb:passo])
    # nota mais grave de cada célula, só onde há acorde de verdade (duas notas diferentes ou mais)
    grave = np.full(len(placar), -1)
    soam = [set() for _ in range(len(placar))]
    for v in notas:
        for x in v:
            for c in range(x.ini, min(x.fim, len(placar))):
                soam[c].add(x.midi)
    for c, q in enumerate(soam):
        # grave que só dobra a melodia em oitava não diz nada sobre o baixo do acorde
        if len({m % 12 for m in q}) > 1 and min(q) % 12 != max(q) % 12:
            grave[c] = min(q)
    por_trecho = []
    for k in range(len(ach)):
        g = grave[k * passo * div:(k + 1) * passo * div]
        por_trecho.append({int(m): float((g == m).mean()) for m in set(g[g >= 0].tolist())})
    inv = harmonia.baixos(ach, por_trecho, soma(baixo) if inst is not None else None)
    acordes, ant = [], None
    for k, (a, b) in enumerate(zip(ach, inv)):
        if a is not None and (a, b) != ant:
            acordes.append((k * passo * div, (*a, b)))
            ant = (a, b)
    return dict(notas=notas, info=info, tons=tons, folga_tom=folga, partes=partes, sugerido=sugerido, acordes=acordes, melodia=melodia, faltou=faltou,
                desvio=float(bp["desvio"]), ganho=float(bp["ganho"]), n=n, instrumental=inst is not None)


def notas_livres(trab, aj, ouvidos):
    """Primeira escuta, sem compasso: só para achar o pulso. Devolve [(instante, duração, é grave, MIDI)]."""
    dur = sf.info(str(trab / "trecho.wav")).duration
    passo = .06
    bordas = np.arange(0, dur + passo, passo)
    placar, _, ata, _, _ = opinioes(trab, *ouvidos, bordas)
    _, sugerido, cv = contar_vozes(trab, ouvidos[0], "MuScriptor" not in ouvidos[1])
    n = vz.ler_vozes(aj["vozes"])[0] or sugerido
    C = len(placar)
    alvo = np.clip(cv[np.clip((np.arange(C) * passo / contar.HOP).astype(int), 0, len(cv) - 1)], 1, n)
    cam = votar.decodificar(placar, n, np.ones(C), np.full(C, passo / .125), alvo=alvo)
    saida = []
    for v, notas in enumerate(vz.em_notas(cam, ata, passo)):
        for x in notas:
            if x.fim - x.ini >= 2:
                saida.append((float(bordas[x.ini]), (x.fim - x.ini) * passo, v == n - 1, x.midi))
    return saida


def fazer_grade(trab, aj, ouvidos):
    recuo = min(15.0, aj["de"])
    det = None
    inst = (trab / "instrumental.wav").exists()
    chave = {"a": _hash(aj["arquivo"]), "de": aj["de"], "ate": aj["ate"]}
    tem_midi = aj.get("midi") and (trab / "mus_pulso.json").exists() and json.loads((trab / "mus_pulso.json").read_text())["batidas"]
    if not tem_midi and not _feito(trab / "bat_ok.json", chave, [trab / "batidas.json"]):
        print("  achando o pulso e os compassos...", flush=True)
        erro = rodar("muscriptor", "batidas.py", [trab / "contexto.wav", trab / "batidas.json"], trab / "batidas.log")
        if erro:
            print("  (sem o detector principal; uso os ataques das vozes)", flush=True)
        else:
            (trab / "bat_ok.json").write_text(json.dumps(chave))
    dur = sf.info(str(trab / "trecho.wav")).duration
    if _feito(trab / "bat_ok.json", chave, [trab / "batidas.json"]):
        det = {k: [t - recuo for t in v] for k, v in json.loads((trab / "batidas.json").read_text()).items()}
    if det is None and "MuScriptor" not in ouvidos[1] and aj.get("midi") and (trab / "mus_pulso.json").exists():
        det = json.loads((trab / "mus_pulso.json").read_text())
        det = det if len(det["batidas"]) >= 6 else None
    t1 = None if aj["tempo1"] is None else aj["tempo1"] - aj["de"]
    bp = ouvidos[0]
    k = np.nonzero(bp["g"] > .3)[0]
    sil = [(float(i / basicpitch.FPS / bp["fator"]), float(bp["g"][i])) for i in k]
    g = ritmo.montar(dur, aj["compasso"], notas_livres(trab, aj, ouvidos), aj["bpm"], t1, det, fixo=aj["fixo"], instrumental=inst, silabas=sil)
    # só os compassos que tocam o trecho
    por = g.por_compasso
    a = 0
    while a + por < len(g.batidas) and g.batidas[a + por] <= .12:
        a += por
    b = len(g.batidas) - 1
    while b - por > a and g.batidas[b - por] >= dur - .12:
        b -= por
    g.batidas = g.batidas[a:b + 1]
    menor = str(aj["menor_nota"])
    cel = float(np.median(np.diff(g.batidas))) / g.divisoes
    if menor == "8" or (menor == "auto" and cel < .095):
        g.divisoes = max(1, g.divisoes // 2)
    return g


def enxugar(r, grade):
    """Tira compassos vazios do começo e do fim."""
    cc = grade.celulas_compasso
    ini = min((v[0].ini for v in r["notas"] if v), default=0) // cc
    fim = -(-max((v[-1].fim for v in r["notas"] if v), default=cc) // cc)
    return ini * cc, max(1, fim - ini)


def guardar_editada(arq, marca):
    """Se você mexeu no arquivo que o programa vai sobrescrever, a sua versão fica guardada com outro nome."""
    if arq.exists() and marca and hashlib.sha1(arq.read_bytes()).hexdigest() != marca:
        k = 1
        while (n := arq.with_name(f"{arq.stem}-editada-{k}{arq.suffix}")).exists():
            k += 1
        arq.rename(n)
        print(f"  Você tinha editado {arq.name}; guardei a sua versão como {n.name}", flush=True)


def salvar(pasta, aj, grade, r, nome_arq, tirada=None):
    marcas = pasta / ".marcas.json"
    m = json.loads(marcas.read_text()) if marcas.exists() else {}
    guardar_editada(pasta / nome_arq, m.get(nome_arq))
    comeco, comp = enxugar(r, grade)
    r["ini_comp"] = comeco // grade.celulas_compasso
    mm = lambda s: f"{int(s) // 60}:{int(s) % 60:02d}"
    dur = grade.batidas[-1]
    sub = f"Trecho {mm(aj['de'])} a {mm(aj['ate'] if aj['ate'] is not None else aj['de'] + dur)}" if aj["de"] or aj["ate"] is not None else ""
    partitura.escrever(pasta / nome_arq, aj["titulo"], sub, grade, r["tons"][comeco // grade.celulas_compasso:], r["notas"], r["info"],
                       r["acordes"] if aj["cifras"] else [], r["melodia"], comeco, comp)
    m[nome_arq] = hashlib.sha1((pasta / nome_arq).read_bytes()).hexdigest()
    marcas.write_text(json.dumps(m))
    dados = dict(tirada=tirada or time.time(), batidas=grade.batidas.tolist(), por=grade.por_compasso, div=grade.divisoes, formula=grade.formula,
                 fonte=grade.fonte, comeco=comeco, compassos=comp, vozes=[i["tipo"] for i in r["info"]],
                 notas=[[(x.ini, x.fim, x.midi, partitura.cor(x.certeza) if not x.travada else "") for x in v] for v in r["notas"]])
    (pasta / ".trabalho" / "dados.json").write_text(json.dumps(dados))
    relatorio(pasta, aj, grade, r, comeco, comp, nome_arq)


def relatorio(pasta, aj, grade, r, comeco, comp, nome_arq):
    cc, div = grade.celulas_compasso, grade.divisoes
    todas = [(x, i) for i, v in enumerate(r["notas"]) for x in v]
    tot = len(todas)
    conta = lambda f: sum(1 for x, _ in todas if f(x))
    pretas = conta(lambda x: x.travada or x.certeza >= partitura.CERTO)
    verm = conta(lambda x: not x.travada and x.certeza < partitura.DUVIDA)
    t = [f"# {aj['titulo']}: o que o programa ouviu", "",
         f"- Partitura: `{nome_arq}` e o mesmo nome em `.pdf`",
         f"- Tom: **{textos_tom(r)}**" + ("" if aj["tom"] or r["folga_tom"] > .06 else " (em dúvida; informe com `--tom`)"),
         f"- Andamento: **{grade.bpm:.0f}** por batida, compasso {grade.formula[0]}/{grade.formula[1]} (fonte: {grade.fonte})"
         + ("" if grade.certeza > .5 else '. Não tenho certeza de onde cai o "1"; informe com `--tempo1`'),
         f"- Vozes: {', '.join(i['nome'] for i in r['info'])}"
         + (f". A melodia principal parece estar em **{r['info'][r['melodia']]['nome']}**" if r["melodia"] is not None else ""),
         f"- Notas: {tot}. Pretas (seguras): **{pretas}**. Laranja (confira): **{tot - pretas - verm}**. Vermelhas (prováveis erros): **{verm}**."]
    if abs(r["desvio"]) > .15:
        t.append(f"- A gravação está cerca de {abs(r['desvio']) * 100:.0f} cents {'acima' if r['desvio'] > 0 else 'abaixo'} do lá 440. Já foi compensado.")
    if r["ganho"] > 1.12:
        t.append("- Gravação difícil: vozes dobradas, efeitos ou muita mistura. O ouvido precisou de reforço; confira com mais cuidado")
    t.append(f"- Estimativa de vozes: até **{r['sugerido']}** notas diferentes ao mesmo tempo (uníssonos contam como uma)")
    for k, m in r["faltou"].items():
        t.append(f"- **{k} não participou**: {m}")
    t += ["", "## Vozes em cada parte do trecho", "", "| De ... a | Estimativa |", "|---|---|"]
    t += [f"| {a} | {b} |" for a, b in contar.descrever([(x + aj["de"], y + aj["de"], n, c) for x, y, n, c in r["partes"]])]
    tp = pasta / ".trabalho" / "tempos.json"
    if tp.exists():
        t += ["", "Tempo de cada etapa pesada: " + ", ".join(f"{k} {v} s" for k, v in json.loads(tp.read_text()).items())]
    t += ["", "## Notas para conferir", ""]
    linhas = []
    q_em = lambda x: harmonia.quintas(r["tons"][min(x.ini // cc, len(r["tons"]) - 1)])
    for x, i in sorted(todas, key=lambda z: (z[0].ini, z[1])):
        if x.travada or x.certeza >= partitura.CERTO:
            continue
        p = x.ini - comeco
        concorda = [k for k, a in x.apoio.items() if a > .5]
        obs = []
        if x.dobrada:
            obs.append("mesma nota de outra voz")
        if x.outra:
            obs.append(f"pode ser {partitura.nome_nota(x.outra, q_em(x), True)}")
        obs.append("ouvida por " + " e ".join(concorda) if concorda else "nenhum ouvido teve certeza")
        linhas.append(f"| {p // cc + 1} | {p % cc // div + 1} | {r['info'][i]['nome']} | {partitura.nome_nota(x.midi, q_em(x), True)} | "
                      f"{'vermelha' if x.certeza < partitura.DUVIDA else 'laranja'} | {'; '.join(obs)} |")
    t += (["| Compasso | Tempo | Voz | Nota | Cor | Observação |", "|---|---|---|---|---|---|"] + linhas) if linhas else ["Nenhuma."]
    (pasta / "relatorio.md").write_text("\n".join(t) + "\n", encoding="utf-8")


def textos_tom(r):
    """"Si menor, passando a Dó sustenido menor no compasso 23"."""
    tons = r["tons"][r.get("ini_comp", 0):]
    p = [harmonia.nome_tom(tons[0])] + [f"{harmonia.nome_tom(b)} a partir do compasso {i + 2}"
                                         for i, (a, b) in enumerate(zip(tons, tons[1:])) if a != b]
    return ", ".join(p)


def empacotar(pasta):
    """Um zip pequeno, sem áudio, com tudo que permite comparar dois resultados."""
    import zipfile
    trab = pasta / ".trabalho"
    with zipfile.ZipFile(pasta / "comparar.zip", "w", zipfile.ZIP_DEFLATED) as z:
        for a in [pasta / "partitura.musicxml", pasta / "relatorio.md", *trab.glob("*.json"), *trab.glob("vespa?.npz"), *trab.glob("*.log")]:
            if a.exists():
                z.write(a, a.name)
        bp = np.load(trab / "bp.npz")
        with z.open("bp.npz", "w") as f:
            np.savez_compressed(f, **{k: (v.astype(np.float16) if v.ndim else v) for k, v in bp.items()})
        if (trab / "principal_rolo.npy").exists():
            with z.open("principal.npz", "w") as f:
                np.savez_compressed(f, r=np.load(trab / "principal_rolo.npy").astype(np.uint8))


def slug(s):
    import re, unicodedata
    s = "".join(c for c in unicodedata.normalize("NFD", s) if not unicodedata.combining(c)).lower()
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-") or "voz"


def audios(pasta, vozes_notas):
    """vozes_notas: [(nome, [(t0, t1, midi)])] em segundos do trecho."""
    trab = pasta / ".trabalho"
    x, _ = audio.ler(trab / "vocal_cheio.wav", SR, mono=True)
    conferir.gerar(pasta / "conferir", x, [(f"{i}-{slug(n)}", v) for i, (n, v) in enumerate(vozes_notas, 1)])
    for a in (pasta / "conferir").glob("separada-*.mp3"):
        a.unlink()
    bp = np.load(trab / "bp.npz")
    fator = float(bp["fator"])
    if (trab / "vespa0.npz").exists():
        z = np.load(trab / "vespa0.npz")
        t = z["t_b"] / fator
        for k in range(len(z["f0_b"])):
            arq = trab / f"vespa_cantor{k}.wav"
            if not arq.exists():
                continue
            m = 69 + 12 * np.log2(np.where(z["f0_b"][k] > 0, z["f0_b"][k], 1) / 440)
            ac = [np.mean([np.mean(np.abs(m[(t >= a) & (t < b)] - p) < .6) if ((t >= a) & (t < b)).any() else 0
                           for a, b, p in v]) if v else 0 for _, v in vozes_notas]
            if max(ac) < .25:
                continue
            i = int(np.argmax(ac))
            y, _ = audio.ler(arq, mono=True)
            audio.gravar_mp3(pasta / "conferir" / f"separada-{i + 1}-{slug(vozes_notas[i][0])}-cantor{k + 1}.mp3", conferir.nivelar(y), SR)


def em_segundos(r, grade):
    b = grade.bordas
    return [(i["nome"], [(float(b[x.ini]), float(b[x.fim]), x.midi) for x in v]) for i, v in zip(r["info"], r["notas"])]


def tirar(pasta, aj, cfg):
    trab = pasta / ".trabalho"
    trab.mkdir(parents=True, exist_ok=True)
    if not BP_MODELO.exists():
        raise SystemExit("Falta instalar. Rode: bash instalar.sh")
    print("Ouvindo..." , flush=True)
    ouvidos = ouvir(trab, aj, cfg)
    grade = fazer_grade(trab, aj, ouvidos)
    print("Votando nota por nota...", flush=True)
    r = decidir(trab, aj, ouvidos, grade)
    salvar(pasta, aj, grade, r, "partitura.musicxml")
    print("Gerando os áudios de conferência...", flush=True)
    audios(pasta, em_segundos(r, grade))
    if cfg["pdf"]:
        pdf.gerar(pasta / "partitura.musicxml", cfg["musescore"])
    empacotar(pasta)
    return r, grade


def estimar(pasta, aj, cfg):
    """Só conta as vozes; a separação fica guardada para o "tirar"."""
    trab = pasta / ".trabalho"
    trab.mkdir(parents=True, exist_ok=True)
    if not BP_MODELO.exists():
        raise SystemExit("Falta instalar. Rode: bash instalar.sh")
    print("Ouvindo...", flush=True)
    bp, _ = ouvir(trab, aj, {**cfg, "ouvidos": {**cfg["ouvidos"], "muscriptor": False, "vespa": False}})
    return contar_vozes(trab, bp, bool(aj.get("midi")))[:2]


# ------------------------------------------------------------------ versão corrigida

def achar_corrigida(pasta, d, arquivo=""):
    """A versão mais nova salva por você: qualquer .mscz da pasta, ou corrigida.musicxml."""
    if arquivo:
        a = Path(arquivo).expanduser()
        if not a.exists():
            raise SystemExit(f"Não achei {arquivo}")
        return a
    c = [*pasta.glob("*.mscz"), *(a for e in (".mscx", ".musicxml", ".xml", ".mxl") for a in pasta.glob("corrigida" + e))]
    novas = [a for a in c if a.stat().st_mtime > d["tirada"]]
    if c and not novas:
        print(f"  {max(c, key=lambda a: a.stat().st_mtime).name} é de antes da última vez que a música foi tirada; não vou usar.")
    return max(novas, key=lambda a: a.stat().st_mtime) if novas else None


def _dados(pasta):
    d = pasta / ".trabalho" / "dados.json"
    if not d.exists() or not (pasta / ".trabalho/bp.npz").exists():
        raise SystemExit("Este trecho ainda não foi tirado. Rode primeiro: bash effata.sh tirar MÚSICA")
    d = json.loads(d.read_text())
    g = ritmo.Grade(np.array(d["batidas"]), d["por"], d["div"], tuple(d["formula"]), d["fonte"])
    return d, g


def conferir_corrigida(pasta, cfg, arquivo=""):
    d, g = _dados(pasta)
    arq = achar_corrigida(pasta, d, arquivo) or pasta / "partitura.musicxml"
    partes = partitura.ler_notas(arq, cfg["musescore"])
    cel = lambda q: np.interp(d["comeco"] + q / g.quartos, np.arange(len(g.bordas)), g.bordas)
    audios(pasta, [(n or f"voz {i}", [(float(cel(a)), float(cel(b)), p) for a, b, p, _ in v]) for i, (n, v) in enumerate(partes, 1)])
    if cfg["pdf"]:
        pdf.gerar(arq, cfg["musescore"])
    return arq


def revisar(pasta, aj, cfg, arquivo=""):
    """Segunda rodada: o que você corrigiu (ou estava preto) fica; o que segue colorido é votado de novo."""
    d, g = _dados(pasta)
    arq = achar_corrigida(pasta, d, arquivo)
    if not arq:
        raise SystemExit(f"Não achei a partitura corrigida. No MuseScore, salve na pasta {pasta} como corrigida.mscz.")
    partes = partitura.ler_notas(arq, cfg["musescore"])
    n = len(partes)
    aj = {**aj, "vozes": "".join(d["vozes"]) if n == len(d["vozes"]) else str(n)}
    C = len(g.bordas) - 1
    antes = [{(a, b, p) for a, b, p, _ in v} for v in d["notas"]] + [set()] * n
    trava = [[PAUSA] * n for _ in range(C)]
    fixas = [[] for _ in range(n)]
    livres = 0
    for v, (_, notas) in enumerate(partes):
        for a, b, p, cor in notas:
            i, j = round(d["comeco"] + a / g.quartos), round(d["comeco"] + b / g.quartos)
            i, j = max(0, i), min(C, max(i + 1, j))
            livre = cor != "" and (i, j, p) in antes[v]
            livres += livre
            for c in range(i, j):
                trava[c][v] = None if livre else p - BASE
            if not livre:
                fixas[v].append((i, j, p))
    r = decidir(pasta / ".trabalho", aj, ouvir(pasta / ".trabalho", aj, cfg), g, travas=lambda _: trava)
    # as notas fixas voltam exatamente como você escreveu; as livres vêm da votação
    for v in range(n):
        novas = [x for x in r["notas"][v] if any(trava[c][v] is None for c in range(x.ini, x.fim))]
        for x in novas:
            while x.ini < x.fim and trava[x.ini][v] is not None: x.ini += 1
            while x.fim > x.ini and trava[x.fim - 1][v] is not None: x.fim -= 1
        r["notas"][v] = sorted([x for x in novas if x.fim > x.ini] +
                               [NotaVoz(i, j, p, travada=True) for i, j, p in fixas[v]], key=lambda x: x.ini)
    if n == len(partes):
        for i, (nome, _) in zip(r["info"], partes):
            i["nome"] = nome or i["nome"]
    salvar(pasta, aj, g, r, "revisada.musicxml", d["tirada"])
    audios(pasta, em_segundos(r, g))
    if cfg["pdf"]:
        pdf.gerar(pasta / "revisada.musicxml", cfg["musescore"])
    return r, g, livres
