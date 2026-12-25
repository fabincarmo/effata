import argparse, json, sys, warnings
from pathlib import Path
warnings.filterwarnings("ignore")
try:
    import tomllib
except ImportError:
    import tomli as tomllib
from . import audio, painel, partitura, tirar as T

RAIZ = Path(__file__).resolve().parent.parent
MUSICAS, SAIDA = RAIZ / "musicas", RAIZ / "saida"
PADRAO = dict(vozes="auto", compasso="4/4", bpm=0.0, tom="", tempo1=None, fixo=False, tom_unico=False, menor_nota="auto", midi="", de=0.0, ate=None, so_vocal=False)


def segundos(t):
    try:
        v = 0.0
        for p in str(t).replace(",", ".").split(":"):
            v = v * 60 + float(p)
        assert v >= 0
        return v
    except Exception:
        raise SystemExit(f"Tempo inválido: {t}. Use minutos:segundos, como 1:05 ou 1:05.5")


def ler_config():
    c = {"musescore": "", "pdf": True, "cifras": True, "compasso": "4/4", "vozes": "auto", "menor_nota": "auto",
         "ouvidos": {"muscriptor": True, "vespa": True, "modelo_muscriptor": "auto"},
         "separar": {"tirar_reverberacao": True, "separar_principal": True, "modelo_vocal": "vocals_mel_band_roformer.ckpt",
                     "modelo_reverberacao": "dereverb_mel_band_roformer_anvuew_sdr_19.1729.ckpt",
                     "modelo_principal": "mel_band_roformer_karaoke_aufr33_viperx_sdr_10.1956.ckpt"}}
    try:
        d = tomllib.loads((RAIZ / "config.toml").read_text(encoding="utf-8"))
    except FileNotFoundError:
        d = {}
    except tomllib.TOMLDecodeError as e:
        raise SystemExit(f"Há um erro em config.toml: {e}")
    for k, v in d.items():
        if isinstance(v, dict) and isinstance(c.get(k), dict):
            c[k].update(v)
        else:
            c[k] = v
    return c


def achar_audio(nome):
    p = Path(nome).expanduser()
    if p.is_file():
        return p.resolve()
    arqs = [a for a in MUSICAS.glob("*") if a.suffix.lower() in audio.EXTENSOES]
    for a in arqs:
        if nome in (a.stem, a.name) or T.slug(nome) == T.slug(a.stem):
            return a
    ops = "\n".join(f"  {a.stem}" for a in sorted(arqs)) or "  (a pasta musicas/ está vazia)"
    raise SystemExit(f'Não achei "{nome}" em musicas/. O que há lá:\n{ops}')


def main():
    ap = argparse.ArgumentParser(prog="bash effata.sh", description="Tira arranjos vocais de ouvido. Guia em FLUXO.md.")
    sub = ap.add_subparsers(dest="cmd")
    sub.add_parser("painel", help="situação de cada música")
    e = sub.add_parser("vozes", help="só estima quantas vozes cantam em cada parte")
    t = sub.add_parser("tirar", help="áudio -> partitura")
    for z in (e, t):
        z.add_argument("musica")
        z.add_argument("--de", help="começo do trecho (1:05)")
        z.add_argument("--ate", help="fim do trecho (1:30)")
        z.add_argument("--trecho", default="", help="nome do trecho, para tirar mais de um da mesma música")
        z.add_argument("--compasso", help="4/4, 3/4, 6/8...")
        z.add_argument("--midi", help="MIDI do MuScriptor para usar no lugar de rodar o modelo")
        z.add_argument("--so-vocal", action="store_true", default=None, help="o áudio já é só de vozes")
        z.add_argument("--do-zero", action="store_true", help="esquece os ajustes guardados")
    t.add_argument("--vozes", help="auto, 3, 4, SATB, SAB, TTB...")
    t.add_argument("--bpm", type=float, help="andamento aproximado, em batidas por minuto")
    t.add_argument("--fixo", action="store_true", default=None, help="a música tem metrônomo: usa o --bpm exato")
    t.add_argument("--tempo1", help='instante, na música, em que cai um "1" de compasso')
    t.add_argument("--tom", help='"Sol maior", "Em"...')
    t.add_argument("--menor-nota", choices=["auto", "8", "16"], help="menor figura do ritmo")
    t.add_argument("--tom-unico", action="store_true", default=None, help="não procura mudança de tom no meio")
    t.add_argument("--titulo")
    for n, h in (("conferir", "refaz os áudios a partir da partitura corrigida"),
                 ("revisar", "vota de novo só o que continua colorido")):
        s = sub.add_parser(n, help=h)
        s.add_argument("musica"); s.add_argument("--trecho", default=""); s.add_argument("--arquivo", default="")
    a = ap.parse_args()
    MUSICAS.mkdir(exist_ok=True)
    if a.cmd in (None, "painel"):
        return painel.mostrar(MUSICAS, SAIDA)
    cfg = ler_config()

    if a.cmd in ("tirar", "vozes"):
        arq = achar_audio(a.musica)
        nome = T.slug(arq.stem) + (f"-{T.slug(a.trecho)}" if a.trecho else "")
        pasta = SAIDA / nome
        aj = {**PADRAO, "vozes": str(cfg["vozes"]), "compasso": cfg["compasso"], "menor_nota": str(cfg["menor_nota"]), "titulo": arq.stem}
        guard = pasta / "ajustes.json"
        if guard.exists() and not a.do_zero:
            aj.update({k: v for k, v in json.loads(guard.read_text()).items() if k in aj})
        for k in ("vozes", "compasso", "bpm", "fixo", "tom", "menor_nota", "so_vocal", "titulo", "tom_unico"):
            if getattr(a, k, None) is not None:
                aj[k] = getattr(a, k)
        for k in ("de", "ate", "tempo1"):
            if getattr(a, k, None) is not None:
                aj[k] = segundos(getattr(a, k))
        if aj["ate"] is not None and aj["ate"] - aj["de"] < 2:
            raise SystemExit("O trecho precisa ter pelo menos 2 segundos. Confira --de e --ate.")
        if aj["bpm"] and not 20 <= aj["bpm"] <= 300:
            raise SystemExit("--bpm deve ficar entre 20 e 300.")
        if aj["fixo"] and not aj["bpm"]:
            raise SystemExit("--fixo precisa do --bpm.")
        T.vz.ler_vozes(aj["vozes"]); T.ritmo.ler_formula(aj["compasso"])
        if aj["tom"]:
            T.harmonia.ler_tom(aj["tom"])
        pasta.mkdir(parents=True, exist_ok=True)
        # MIDI ao lado do áudio, com o mesmo nome, entra sozinho
        lado = next((m for e in (".mid", ".midi") if (m := arq.with_suffix(e)).exists()), None)
        if a.midi:
            m = Path(a.midi).expanduser()
            if not m.is_file():
                raise SystemExit(f"Não achei o MIDI {a.midi}")
            aj["midi"] = str(m.resolve())
        elif aj["midi"] and not Path(aj["midi"]).is_file():
            aj["midi"] = ""
        if not aj["midi"] and lado:
            aj["midi"] = str(lado)
        guardar = lambda: guard.write_text(json.dumps({**aj, "musica": arq.stem, "caminho": str(arq)}, ensure_ascii=False, indent=1))
        if a.cmd == "vozes":
            ps, n = T.estimar(pasta, {**aj, "arquivo": arq}, cfg)
            guardar()
            print("\nVozes em cada parte:\n")
            for t, d in T.contar.descrever([(x + aj["de"], y + aj["de"], q, c) for x, y, q, c in ps]):
                print(f"  {t:16} {d}")
            print(f"\nSugestão: {n} pauta(s). Uníssonos contam como uma voz, então pode haver mais gente cantando.")
            print(f'Para seguir: bash effata.sh tirar "{arq.stem}"' + (f" --trecho {a.trecho}" if a.trecho else "") + f" --vozes {n}\n")
            return
        r, g = T.tirar(pasta, {**aj, "arquivo": arq, "cifras": cfg["cifras"]}, cfg)
        guardar()
        resumo(r, g, pasta, "partitura.musicxml")
        return
    pasta = SAIDA / (T.slug(a.musica) + (f"-{T.slug(a.trecho)}" if a.trecho else ""))
    if a.cmd == "conferir":
        print("Áudios refeitos a partir de", T.conferir_corrigida(pasta, cfg, a.arquivo).name, "em", pasta / "conferir")
        return
    try:
        aj = json.loads((pasta / "ajustes.json").read_text())
    except FileNotFoundError:
        raise SystemExit("Este trecho ainda não foi tirado. Rode primeiro: bash effata.sh tirar MÚSICA")
    arq = Path(aj["caminho"])
    if not arq.exists():
        arq = achar_audio(aj["musica"])
    r, g, livres = T.revisar(pasta, {**aj, "arquivo": arq, "cifras": cfg["cifras"]}, cfg, a.arquivo)
    print(f"Votei de novo {livres} nota(s) que continuavam coloridas; o resto ficou como você deixou.")
    resumo(r, g, pasta, "revisada.musicxml")


def resumo(r, g, pasta, arq):
    n = [x for v in r["notas"] for x in v]
    p = sum(x.travada or x.certeza >= partitura.CERTO for x in n)
    v = sum(not x.travada and x.certeza < partitura.DUVIDA for x in n)
    print(f"\n{len(r['info'])} vozes ({', '.join(i['nome'] for i in r['info'])}), {T.textos_tom(r)}, "
          f"{g.formula[0]}/{g.formula[1]}, {g.bpm:.0f} por minuto")
    print(f"{len(n)} notas: {p} seguras, {len(n) - p - v} laranja, {v} vermelhas")
    p = (pasta / arq).with_suffix(".pdf")
    pdf = f"  PDF:        {p}\n" if p.exists() else ""
    print(f"\n  Partitura:  {pasta / arq}\n{pdf}  Conferir:   {pasta / 'conferir'}\n  Relatório:  {pasta / 'relatorio.md'}\n  Para comparar com outra máquina: {pasta / 'comparar.zip'}\n")


main()
