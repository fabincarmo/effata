# Instalar (uma vez só, Linux)

Precisa de cerca de 25 GB livres, internet e, de preferência, uma placa NVIDIA. Os modelos rodam um de cada vez para tentar caber em 6 GB (RTX 2060), mas isso ainda não foi testado numa placa de verdade.

O MuseScore precisa estar instalado: é ele que gera o PDF e lê os `.mscz` corrigidos. Se o programa não o encontrar, escreva o caminho em `musescore`, no `config.toml`.

## 1. Rodar o instalador

Se você instalou quando o projeto se chamava `coral-ouvido`, rode assim mesmo: ele aproveita o que já foi baixado.

Abra um terminal dentro da pasta `effata`:

```
bash instalar.sh
```

Ele cria quatro ambientes separados em `~/.local/share/effata` e não mexe no resto do computador nem no Coral Estúdio. Na primeira vez, o MuScriptor vai reclamar que falta uma conta. É o passo 2.

## 2. Liberar o MuScriptor

O modelo exige uma conta gratuita no Hugging Face. Se for usar só o MuScriptor do site (veja FLUXO.md), pule este passo e coloque `muscriptor = false` em `config.toml`: o MIDI do site continua valendo.

1. Crie a conta em https://huggingface.co e entre.
2. Abra https://huggingface.co/MuScriptor/muscriptor-large e aceite os termos. Faça o mesmo na página do `muscriptor-medium`, que é o plano B quando o grande não cabe na placa. Se o endereço tiver mudado, a mensagem de erro do instalador mostra o certo.
3. Em https://huggingface.co/settings/tokens, crie um token do tipo **Read** e copie.
4. No terminal, rode a linha abaixo e cole o token quando ele pedir:

```
~/.local/share/effata/muscriptor/bin/hf auth login
```

5. Baixe os modelos:

```
bash instalar.sh --modelos
```

## Se algo der errado

| Mensagem | O que fazer |
|---|---|
| "a placa de vídeo não foi reconhecida" | Atualize o driver da NVIDIA (no Ubuntu/Mint: Drivers Adicionais), reinicie, apague `~/.local/share/effata` e rode `bash instalar.sh` |
| "Faltou: ..." | Rode de novo `bash instalar.sh`; ele continua de onde parou |
| Um ouvido "ficou de fora" ao tirar uma música | O motivo aparece na tela e no `relatorio.md`. O programa segue com os outros |
| "Sem PDF: não encontrei o MuseScore" | Escreva o caminho dele em `musescore`, no `config.toml` |
| Falta de memória na placa | Feche navegador e jogos. Se continuar, em `config.toml` use `modelo_muscriptor = "medium"` ou `"small"` |

## Atualizar para uma versão nova

1. Guarde as suas pastas `musicas/` e `saida/`, e o `config.toml`, se você mudou algo nele.
2. Baixe a pasta de novo e coloque as suas de volta dentro dela.
3. Rode `bash instalar.sh`. O que já foi baixado não baixa de novo.

## Remover tudo

Apague `~/.local/share/effata` e `~/.cache/effata` (e `coral-ouvido`, nos mesmos lugares, se existir). Os modelos do MuScriptor e do VESPA ficam em `~/.cache/huggingface`.
