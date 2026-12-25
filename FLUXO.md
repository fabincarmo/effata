# Fluxo de trabalho

```
música do artista ─► tirar ─► MuseScore (conferir as coloridas) ─► revisar ─► seus vídeos ou seu coral
```

## 1. Colocar a música

Copie o arquivo original (mp3, wav, flac, m4a...) para `musicas/`, por exemplo `musicas/minha-musica.mp3`. **Use a música completa, com instrumentos**: a banda ajuda a achar o compasso e os acordes. Não precisa passar por um removedor antes. Se só tiver o vocal, também serve: o programa percebe e segue sem a banda.

Anote o começo e o fim do trecho com abertura de vozes. O ideal é de 15 a 40 segundos, começando no início de um compasso.

## 2. Quantas vozes são? (opcional)

```
bash effata.sh vozes minha-musica --de 1:05 --ate 1:32
```

Mostra, parte por parte, se é solo, melodia dobrada em oitava, 2, 3 ou 4 vozes. Vozes em uníssono contam como uma. A separação feita aqui já fica pronta para o passo seguinte.

## 3. Tirar

```
bash effata.sh tirar minha-musica --de 1:05 --ate 1:32
```

Quanto mais você informar, melhor sai. O que mais ajuda, em ordem:

```
bash effata.sh tirar minha-musica --de 1:05 --ate 1:32 --vozes 3 --bpm 72 --tom "Sol maior" --tempo1 1:05.4
```

O `--tom` é o do começo do trecho; se a música modular, ele tenta achar sozinho.

`--tempo1` é o instante da música em que cai um "1" de compasso. Os ajustes ficam guardados: para mudar só um, rode de novo só com ele, como `bash effata.sh tirar minha-musica --bpm 74`. A parte demorada não se repete.

O resultado aparece em `saida/minha-musica/`:

| Arquivo | Para quê |
|---|---|
| `partitura.musicxml` | A partitura, uma pauta por voz, com acordes |
| `partitura.pdf` | A mesma partitura, para imprimir ou ver no celular |
| `conferir/` | Áudios para revisar de ouvido |
| `relatorio.md` | Tom, modulações, andamento, vozes em cada parte e a lista das notas em dúvida |
| `comparar.zip` | Tudo que os ouvidos perceberam, sem áudio. Serve para comparar dois resultados |

**Primeiro confira tom, compasso e andamento no relatório.** Se um deles estiver errado, corrija com a opção e rode de novo antes de mexer em nota.

### Usar o MuScriptor do site

Se preferir não rodar o MuScriptor no computador, gere o MIDI no site dele com o **mesmo áudio**, salve em `musicas/` com o mesmo nome (`minha-musica.mid`) e rode `tirar` normalmente. O programa encaixa o MIDI na gravação e usa como segundo ouvido.

## 4. Conferir no MuseScore

Abra `partitura.musicxml`. As cores dizem onde olhar:

| Cor | Significado |
|---|---|
| Preta | Segura |
| Laranja | Confira |
| Vermelha | Provavelmente errada. Em cima aparece a segunda opção, como "Lá?" |

Em `conferir/`, cada áudio tem **a gravação à esquerda e a voz escrita à direita**. Use fones: se as duas "brigarem", a nota está errada.

| Áudio | O que é |
|---|---|
| `2-contralto.mp3` | Gravação e contralto escrito |
| `2-contralto-lento.mp3` | O mesmo, a 60% da velocidade |
| `todas.mp3` | Gravação e todas as vozes escritas |
| `so-a-partitura.mp3` | Só o que foi escrito |
| `separada-2-contralto-...mp3` | O cantor isolado pelo VESPA, quando ele participou |

Corrija as notas e **salve na mesma pasta** (Arquivo > Salvar como, `corrigida.mscz`).

## 5. Ouvir de novo a sua correção

```
bash effata.sh conferir minha-musica
```

Refaz os áudios de `conferir/` com a sua versão e cria o PDF dela (`corrigida.pdf`).

## 6. Revisar (opcional)

```
bash effata.sh revisar minha-musica
```

O que você corrigiu e o que estava preto fica como está. O que continua colorido é votado de novo, agora apoiado nas suas correções. Sai em `revisada.musicxml` e `revisada.pdf`. Vale a pena quando você corrigiu várias notas de um acorde e quer ajuda com o resto. Para prender uma nota colorida que já estava certa, pinte-a de preto antes de salvar.

## 7. Levar para outros programas

A partitura final é um MusicXML comum: abre no MuseScore, Sibelius, Finale, Dorico e outros. Este projeto ainda não escreve a letra; acrescente no MuseScore.

Para gerar vídeos, guia do Reaper ou tutoriais, copie o arquivo para a pasta `partituras/` do **Coral Estúdio** ou do **Coral Mosaico**.

## Mais de um trecho da mesma música

```
bash effata.sh tirar minha-musica --trecho ponte --de 2:40 --ate 3:05
```

Fica em `saida/minha-musica-ponte/`. Nos outros comandos, use o mesmo `--trecho ponte`.

`bash effata.sh`, sem mais nada, mostra a situação de cada música.
