# Bíblia Comentada

Leitor bíblico estático, leve e responsivo, com os 66 livros de Gênesis a Apocalipse. O usuário escolhe livro, capítulo e versículo e expande o comentário logo abaixo do texto bíblico.

## Abrir o site

No terminal, dentro desta pasta:

```bash
./serve.sh
```

Depois abra `http://127.0.0.1:4173`. Um pequeno servidor local é necessário porque os capítulos são carregados sob demanda.

## Recursos

- 66 livros e 1.189 capítulos;
- texto bíblico em português (Bíblia Livre) e inglês (King James Version), alternável no topo;
- mais de 24 mil entradas de comentário organizadas por versículo;
- comentário original em inglês e tradução em português, alternáveis no topo;
- parágrafos, títulos, negritos e itálicos preservados, sem quebras artificiais de linha;
- notas adicionais e referências complementares;
- 190 ilustrações e mapas extraídos e otimizados em WebP;
- temas claro e escuro, com preferências salvas no dispositivo;
- links diretos como `#joao/3/16`;
- carregamento sob demanda, interface acessível e cache para uso offline;
- aplicativo Android que inclui todo o conteúdo para leitura sem internet.

## Fontes

- Versículos em português: **Bíblia Livre**, distribuída em domínio público pelo projeto [damarals/biblias](https://github.com/damarals/biblias).
- Versículos em inglês: **King James Version (KJV)**, texto 1769 em domínio público distribuído por [eBible.org](https://ebible.org/Scriptures/eng-kjv2006_usfm.zip).
- Comentários e ilustrações: os sete volumes locais de *Seventh-day Adventist Bible Commentary*.
- Tradução: modelo local [Helsinki-NLP/opus-mt-tc-big-en-pt](https://huggingface.co/Helsinki-NLP/opus-mt-tc-big-en-pt), com o texto-fonte em inglês sempre preservado.

## Estrutura

```text
index.html                  Interface principal
src/app.js                  Navegação e carregamento sob demanda
src/styles.css              Temas e layout responsivo
data/catalog.json           Catálogo dos 66 livros
data/<livro>/<capítulo>.json
assets/commentary/          Ilustrações otimizadas
tools/build_library.py      Extração e organização dos comentários
tools/extract_images.py     Extração, compressão e posicionamento de imagens
tools/translate_library.py  Tradução local com cache retomável
tools/add_kjv_verses.py     Inclusão do texto bíblico KJV em inglês
tools/validate_data.py      Validação integral antes da publicação
vendor/biblia-livre/        Texto-fonte dos 66 livros
android/                    Projeto do aplicativo Android offline
```

## Regenerar e validar

O pipeline requer Python 3, `pdftohtml`, `pdfimages`, `cwebp`, CTranslate2 e SentencePiece. Depois de gerar os XMLs dos sete volumes:

```bash
python3 tools/build_library.py --xml-dir /caminho/dos/xmls --output-dir /caminho/data-en
python3 tools/extract_images.py --xml-dir /caminho/dos/xmls --data-dir /caminho/data-en --asset-dir /caminho/assets/commentary
python3 tools/translate_library.py --input-dir /caminho/data-en --output-dir /caminho/data-bilingual --model-dir /caminho/modelo --cache /caminho/cache.sqlite3
python3 tools/add_kjv_verses.py --archive /caminho/eng-kjv2006_usfm.zip --data-dir /caminho/data-bilingual
python3 tools/validate_data.py --data-dir /caminho/data-bilingual --asset-root /caminho
```

O site não usa framework, fonte externa, banco de dados ou JavaScript de terceiros. No navegador, cada acesso baixa apenas o catálogo e os capítulos consultados.

## Android

O APK instalável está disponível na página de [versões do projeto](https://github.com/iapeTEC/biblia-comentada/releases/latest). Ele requer Android 7.0 ou mais recente e inclui os 66 livros, os dois idiomas e as imagens para leitura completamente offline.

Para recompilar localmente:

```bash
cd android
./gradlew assembleDebug --no-daemon --max-workers=1
```
