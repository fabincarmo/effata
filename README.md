<h1>
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="imagens/logo-escuro.svg">
    <img src="imagens/logo.svg" alt="Effatá" width="360">
  </picture>
</h1>

*Abre os ouvidos, abre as vozes.*

[English](README.en.md)

Tira arranjos vocais de ouvido: você entrega a gravação e o trecho, ele devolve a partitura (MuseScore e PDF) com cada voz numa pauta, acordes cifrados e **as notas em dúvida coloridas**. Feito para música sacra, de coral a canção católica de hoje.

![Partitura gerada pelo programa, com notas pretas, laranja e vermelhas](imagens/exemplo.png)

*Saída do exemplo que vem na pasta, só com o primeiro ouvido e sem nenhuma correção. Preto é seguro, laranja pede conferência, vermelho provavelmente está errado.*

> **Effatá** é a palavra que Jesus diz ao curar o surdo: "abre-te" (Marcos 7,34).

O resultado é um rascunho muito adiantado, não uma partitura pronta: conte com uma revisão de ouvido. Roda no Linux, no terminal, no seu próprio computador.

**Comece por [INSTALAR.md](INSTALAR.md), depois [FLUXO.md](FLUXO.md)**, o passo a passo do trabalho.

Teste rápido, com o exemplo que já vem na pasta (o começo de Noite Feliz, com vozes e banda sintetizadas):

```
bash effata.sh tirar exemplo --compasso 6/8
```

## Como ele pensa

1. **Separa**: tira o instrumental, reduz a reverberação e separa a voz principal das de apoio.
2. **Três ouvidos** escutam as vozes: Basic Pitch (Spotify), MuScriptor e VESPA.
3. **Pulso e compasso** vêm do detector Beat This! e dos ataques das vozes; vale o que explicar melhor as notas.
4. **Votação**: escolhe o caminho mais provável para todas as vozes juntas, considerando os ouvidos, o tom (inclusive modulações), os acordes da banda, a região de cada voz, o cantor e quantas vozes cantam em cada parte. Onde só há solo, as outras pautas descansam.
5. **Escreve** a partitura, dá nota de confiança a cada nota e gera os áudios de conferência.

## Separação do vocal (os modelos do UVR)

Todo `tirar` ou `vozes` começa separando a voz da banda, sem você pedir. O programa usa o `audio-separator`, que roda os modelos do Ultimate Vocal Remover (UVR) direto no terminal. São três etapas: tirar a banda, reduzir a reverberação e separar a voz principal das de apoio.

- **A banda não é jogada fora**: ela ajuda no compasso e nos acordes. Por isso, prefira a música completa.
- **Áudio só de vozes**: ele percebe, avisa e segue. Com `--so-vocal`, pula a primeira etapa e ganha tempo.
- **Separar no próprio UVR** também dá: coloque só o vocal em `musicas/` e use `--so-vocal`. Você perde a ajuda da banda.
- **Trocar o modelo**: escreva o nome do arquivo do modelo em `modelo_vocal`, no `config.toml`, e rode `bash instalar.sh --modelos`. Só os modelos que já vêm configurados foram testados.
- **Desligar etapas**: `tirar_reverberacao = false` e `separar_principal = false`, no mesmo arquivo.

## Acordes cifrados

Saem sempre em cima da pauta de cima, a cada mudança de harmonia. Quando o baixo não é a tônica, a inversão aparece: `D/F♯`, `A/C♯`, `G/B`.

- Com a banda, o baixo vem dos instrumentos. Só com vozes, vem da voz mais grave; se ela apenas dobra a melodia em oitava, não marco inversão, porque não dá para saber.
- Só conto como inversão a terça, a quinta ou a sétima do acorde. Baixo de passagem fica de fora.
- Tipos: maior, menor, 7, m7, 7M, sus4, diminuto e m7(b5). Nonas e outras tensões ainda não.
- As cifras não têm cor de dúvida: confira de ouvido. O `revisar` recalcula as cifras; o `conferir`, não.
- Para tirar as cifras, use `cifras = false` em `config.toml`.

## Comandos

| Comando | O que faz |
|---|---|
| `bash effata.sh` | Situação de cada música |
| `bash effata.sh vozes MÚSICA` | Só estima quantas vozes cantam em cada parte, antes de escrever |
| `bash effata.sh tirar MÚSICA` | Áudio para partitura |
| `bash effata.sh conferir MÚSICA` | Refaz os áudios com a sua partitura corrigida |
| `bash effata.sh revisar MÚSICA` | Vota de novo só o que continua colorido |

## Opções de `tirar`

| Opção | Para que serve |
|---|---|
| `--de 1:05 --ate 1:32` | Trecho da música |
| `--vozes 3` | Quantidade, ou formação: `SATB`, `SAB`, `SSA`, `TTB`, `TTBB`. Letras: S, M (mezzo), A, T, R (barítono), B. No automático ele conta até 4 |
| `--bpm 72` | Andamento aproximado, por batida (em 6/8, a batida é a semínima pontuada) |
| `--fixo` | A música foi gravada com metrônomo: usa exatamente o `--bpm` |
| `--compasso 3/4` | Fórmula de compasso (padrão 4/4). Ele não descobre sozinho |
| `--tempo1 1:05.4` | Instante da música em que cai um "1" |
| `--tom "Mi menor"` | Tom do começo. As modulações ele procura sozinho. Aceita também `Em`, `Bb`, `F#m` |
| `--tom-unico` | Não procura mudança de tom no meio da música |
| `--menor-nota 8` | Ritmo mais limpo, sem semicolcheias |
| `--midi arquivo.mid` | Usa um MIDI já gerado pelo MuScriptor, por exemplo no site, em vez de rodar o modelo |
| `--so-vocal` | O áudio já é só de vozes: não tenta tirar a banda |
| `--trecho ponte` | Nome do trecho, para tirar mais de um |
| `--titulo "Nome"` | Título na partitura |
| `--do-zero` | Esquece os ajustes guardados |

O comando `vozes` aceita `--de`, `--ate`, `--trecho`, `--compasso`, `--midi`, `--so-vocal` e `--do-zero`. Os comandos `conferir` e `revisar` aceitam `--trecho` e `--arquivo caminho`, para usar uma partitura corrigida que está em outro lugar.

Padrões e escolha dos ouvidos ficam em `config.toml`. **Em corais, onde ninguém é solista, use `separar_principal = false`.**

## Pastas

| Pasta | Conteúdo |
|---|---|
| `musicas/` | **Você coloca aqui** os áudios. Um `.mid` do MuScriptor com o mesmo nome do áudio entra sozinho |
| `saida/MÚSICA/` | Partitura, áudios e relatório |
| `motor/` | O programa |
| `ajudantes/` | Os scripts que chamam cada modelo |
| `imagens/` | Logo e figuras deste texto |

Por dentro do `motor/`, para quem for mexer no código:

| Arquivo | O que faz |
|---|---|
| `__main__.py`, `painel.py` | Comandos, opções e a situação de cada música |
| `tirar.py` | O caminho completo, do áudio à partitura; também `conferir`, `revisar` e o relatório |
| `basicpitch.py`, `midi.py` | Primeiro ouvido e leitura do MIDI do MuScriptor |
| `votar.py` | A votação. Os pesos ficam em `PESO`, no começo do arquivo |
| `contar.py`, `vozes.py` | Quantas vozes, os nomes delas e a nota de confiança |
| `ritmo.py`, `harmonia.py` | Pulso e compasso; tom, modulações, acordes e baixo invertido |
| `partitura.py`, `pdf.py` | MusicXML, leitura da versão corrigida e PDF |
| `audio.py`, `conferir.py` | Ler e gravar áudio; áudios de conferência |

Se você editar `partitura.musicxml` e rodar `tirar` de novo, a sua versão fica guardada como `partitura-editada-1.musicxml`.

## O que foi medido

Dois trechos de 30 s de canto humano a 4 vozes, com a altura de cada cantor conhecida:

| Situação | Notas achadas | Achadas já na voz certa |
|---|---|---|
| Só Basic Pitch, depois de misturar uma banda sintética e separar | 93% e 90% | 78% e 87% |
| Basic Pitch + VESPA, vocal limpo | 97% e 95% | 91% e 93% |

- Com esses dois ouvidos, 98% a 99% das notas pretas estavam certas e na voz certa. Parte dos ajustes foi feita com esses mesmos trechos, então espere um pouco menos em música nova.
- Na linha do VESPA entraram as previsões publicadas pelos autores do modelo, não o modelo rodando.
- Em ritmo, com três músicas sintetizadas, o andamento saiu certo nas três, e 83% a 96% das notas achadas começaram no lugar certo. O "1" do compasso saiu errado em uma, de 9 segundos.
- Numa sequência sintetizada de 20 acordes, 8 deles invertidos, acertou os 20, com e sem banda. Música de verdade é bem mais difícil.
- A contagem de vozes acertou os cinco trechos reais de 2 a 4 vozes (ela só vai até 4).

**Teste com música católica atual** (um Santo de 1:43, já sem a banda), comparando com o MIDI do MuScriptor online. Não é medida de acerto, porque não havia partitura para conferir:

| Ouvidos | Notas | Do que o MuScriptor ouviu, o quanto entrou na partitura |
|---|---|---|
| Só Basic Pitch | 237 | 53% |
| Basic Pitch + MuScriptor | 332 | 91% |

Das notas pretas da primeira linha, 87% também estavam no MIDI do MuScriptor; das coloridas, 56%.

**Gravações modernas** são mais difíceis do que coral: vozes dobradas, efeitos e uníssonos deixam os ouvidos menos seguros. O programa percebe isso, reforça o ouvido e avisa no relatório.

**Ainda não testado:** os três ouvidos juntos, o MuScriptor e o VESPA rodando neste programa, o Beat This! e placa de vídeo. O PDF e a leitura de `.mscz` foram testados com o MuseScore 3, não com o 4.

## Onde ele erra mais

- Vozes dobradas em uníssono ou oitava: pode não perceber.
- Vozes de apoio muito baixas na mixagem, e a voz do meio em geral.
- Vozes que se cruzam: ele escreve sempre a mais aguda na pauta de cima.
- Ritmo solto, com muito rubato: use `--bpm` e `--tempo1`.
- Vocoder, efeitos pesados e trechos falados.
- Letra: ainda não escreve.

## Licença, direitos e créditos

O código deste projeto é livre, sob a [licença MIT](LICENSE). Os modelos não vêm junto: cada um é baixado da origem, com a licença própria.

Os modelos do MuScriptor e do VESPA têm licença não comercial (CC BY-NC 4.0). Os termos do MuScriptor também exigem direitos sobre a música transcrita. Publicar o arranjo de outra pessoa pode exigir autorização da editora.

Basic Pitch (Spotify, Apache 2.0), MuScriptor (Kyutai e Mirelo), VESPA e M0TET (Junyoung Koh e Hao-Wen Dong), Beat This! (JKU Linz), python-audio-separator e os modelos RoFormer de Kimberley Jensen, anvuew, aufr33 e viperx.
