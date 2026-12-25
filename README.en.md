<h1>
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="imagens/logo-escuro.svg">
    <img src="imagens/logo.svg" alt="Effatá" width="360">
  </picture>
</h1>

*Open the ears, open the voices.*

[Português](README.md)

Transcribes vocal arrangements by ear. Give it a recording and an excerpt; it returns a score (MusicXML and PDF) with one staff per voice, chord symbols, and **doubtful notes in colour**. Made for sacred music, from choirs to contemporary Catholic songs.

![Generated score with black, orange and red notes](imagens/exemplo.png)

*Uncorrected output for the bundled example, using only the first ear. Black is reliable, orange needs checking, red is probably wrong.*

> **Effatá** ("be opened") is the word Jesus says when healing the deaf man (Mark 7:34).

Expect a strong draft, not a finished score. Runs locally on Linux, from the terminal. The program's messages, file names and full documentation are in Portuguese.

## How it works

1. **Separation**: removes the band, reduces reverb and splits lead from backing vocals, using Ultimate Vocal Remover models through `audio-separator`. The band is kept to help with beat and chords.
2. **Three "ears"** listen to the voices: Basic Pitch, MuScriptor and VESPA.
3. **Voting**: a joint search picks the most likely path for all voices at once, weighing the ears, key (including modulations), harmony, vocal range and how many voices sing in each section.
4. **Score**: every note gets a confidence level, and you get audio files with the recording in one ear and the written part in the other.

## Quick start

```
bash instalar.sh
bash effata.sh tirar exemplo --compasso 6/8
```

About 25 GB of disk; an NVIDIA card is recommended. MuScriptor needs a free Hugging Face account, or you can drop in a MIDI file made on its website. For your own song, put the file in `musicas/`:

```
bash effata.sh tirar my-song --de 1:05 --ate 1:32 --vozes 4 --tom "Bm" --compasso 6/8
```

| Command | What it does |
|---|---|
| `vozes` | Estimates how many voices sing in each section |
| `tirar` | Audio to score |
| `conferir` | Rebuilds the check audio from your corrected score |
| `revisar` | Votes again only on notes still in colour |

Main options: `--de` / `--ate` (from / to), `--vozes` (number or formation, such as `SATB`), `--compasso` (time signature), `--tom` (key), `--bpm`, `--tempo1` (time of a downbeat), `--so-vocal` (audio is already vocals only).

## Status

Tested on short choir clips with known answers and one full song. Not yet tested: all three ears together, MuScriptor and VESPA running inside this program, and GPU use. Figures and known weaknesses are in the [Portuguese README](README.md).

## Licence

Code under the [MIT licence](LICENSE). Models are not bundled; each is downloaded from its source under its own terms. MuScriptor and VESPA weights are non-commercial (CC BY-NC 4.0). Publishing someone else's arrangement may require permission.
