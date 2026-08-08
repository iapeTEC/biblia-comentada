# Bíblia Comentada

Primeira parte do projeto: um leitor bíblico estático e muito leve, com Mateus, Marcos, Lucas e João. O usuário escolhe livro, capítulo e versículo e expande o comentário logo abaixo do texto bíblico.

## Abrir o site

No terminal, dentro desta pasta:

```bash
./serve.sh
```

Depois abra `http://127.0.0.1:4173` no navegador. Um servidor local é necessário porque os capítulos são carregados sob demanda; abrir o `index.html` diretamente como arquivo bloqueia esse carregamento em navegadores modernos.

## O que já está pronto

- 89 capítulos dos quatro Evangelhos;
- texto bíblico em português;
- mais de 3.000 entradas de comentário extraídas e organizadas por versículo;
- parágrafos, negritos e itálicos preservados, sem as quebras artificiais do PDF;
- notas adicionais e referências de Ellen G. White no final de cada capítulo;
- cinco imagens/mapas extraídos do volume e posicionados na introdução ou no versículo relacionado;
- tema claro e escuro com preferência salva no navegador;
- links diretos, como `#joao/3/16`;
- interface responsiva, acessível e instalável, com cache para leitura offline após o primeiro acesso.

## Fontes

- Versículos: **Bíblia Livre**, distribuída em domínio público pelo projeto [damarals/biblias](https://github.com/damarals/biblias).
- Comentários e imagens: arquivo local `Vol 5 - Mateus a João .pdf`, *Seventh-day Adventist Bible Commentary*, volume 5.

O comentário do PDF está em inglês e foi mantido no idioma original para evitar alterações de sentido. A interface e o texto bíblico estão em português.

## Estrutura

```text
index.html                  Interface principal
src/app.js                  Navegação e carregamento sob demanda
src/styles.css              Temas e layout responsivo
data/catalog.json           Catálogo dos livros
data/<livro>/<capítulo>.json
assets/images/              Imagens otimizadas extraídas do PDF
tools/build_data.py         Pipeline reprodutível de extração
tools/validate_data.py      Validação dos dados gerados
vendor/biblia-livre/        Texto-fonte dos quatro Evangelhos
```

## Regenerar os dados

Requer Python 3, `pdftohtml`, `pdfimages` e, opcionalmente, `cwebp`:

```bash
python3 tools/build_data.py
python3 tools/validate_data.py
```

Durante o desenvolvimento é possível reutilizar um XML já extraído:

```bash
python3 tools/build_data.py --xml /tmp/vol5.xml
```

O site não usa framework, fonte externa, banco de dados ou JavaScript de terceiros. Cada acesso baixa apenas o catálogo e o capítulo atual.
