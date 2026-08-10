(() => {
  "use strict";

  const elements = {
    book: document.querySelector("#bookSelect"),
    chapter: document.querySelector("#chapterSelect"),
    verse: document.querySelector("#verseSelect"),
    status: document.querySelector("#pickerStatus"),
    eyebrow: document.querySelector("#chapterEyebrow"),
    title: document.querySelector("#chapterTitle"),
    summary: document.querySelector("#chapterSummary"),
    verses: document.querySelector("#verses"),
    notice: document.querySelector("#readerNotice"),
    extras: document.querySelector("#chapterExtras"),
    extraSections: document.querySelector("#extraSections"),
    previous: document.querySelector("#previousChapter"),
    next: document.querySelector("#nextChapter"),
    introductionButton: document.querySelector("#introductionButton"),
    introductionDialog: document.querySelector("#introductionDialog"),
    introductionTitle: document.querySelector("#introductionTitle"),
    introductionContent: document.querySelector("#introductionContent"),
    aboutDialog: document.querySelector("#aboutDialog"),
    aboutButton: document.querySelector("#aboutButton"),
    footerAboutButton: document.querySelector("#footerAboutButton"),
    languageButton: document.querySelector("#languageButton"),
    themeButton: document.querySelector("#themeButton"),
    verseTemplate: document.querySelector("#verseTemplate"),
  };

  const state = {
    catalog: null,
    route: null,
    chapterData: null,
    requestId: 0,
    language: localStorage.getItem("biblia-comment-language") === "en" ? "en" : "pt",
  };

  const chapterCache = new Map();
  const introductionCache = new Map();

  const escapeHtml = (value) => String(value)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");

  const pluralize = (count, singular, plural) => `${count} ${count === 1 ? singular : plural}`;

  const localized = (value, fallback = "") => {
    if (typeof value === "string") return value || fallback;
    if (!value || typeof value !== "object") return fallback;
    return value[state.language] || value.en || value.pt || fallback;
  };

  const verseText = (value) => {
    if (typeof value === "string") return state.language === "pt" ? value : "";
    if (!value || typeof value !== "object") return "";
    return typeof value[state.language] === "string" ? value[state.language] : "";
  };

  const visibleVerses = (verses) => verses.filter((verse) => verseText(verse.text).trim());

  const bibleVersionName = () => localized(
    state.catalog?.bible?.name,
    state.language === "en" ? "King James Version (KJV)" : "Bíblia Livre",
  );

  const displayBookName = (book) => (
    state.language === "en" ? book.englishName || book.name : book.name
  );

  const bookById = (bookId) => state.catalog?.books.find((book) => book.id === bookId);

  const routeFromLocation = () => {
    const parts = location.hash.replace(/^#\/?/, "").split("/").filter(Boolean);
    const requestedBook = bookById(parts[0]) ? parts[0] : state.catalog.books[0].id;
    const book = bookById(requestedBook);
    const requestedChapter = Number.parseInt(parts[1], 10);
    const chapter = Number.isInteger(requestedChapter)
      ? Math.min(Math.max(requestedChapter, 1), book.chapters.length)
      : 1;
    const requestedVerse = Number.parseInt(parts[2], 10);
    const verseLimit = book.chapters[chapter - 1].verses;
    const verse = Number.isInteger(requestedVerse) && requestedVerse >= 1 && requestedVerse <= verseLimit
      ? requestedVerse
      : null;
    return { bookId: book.id, chapter, verse };
  };

  const routeHash = ({ bookId, chapter, verse }) => `#${bookId}/${chapter}${verse ? `/${verse}` : ""}`;

  function navigate(route, { replace = false } = {}) {
    const nextHash = routeHash(route);
    if (location.hash !== nextHash) {
      history[replace ? "replaceState" : "pushState"](null, "", nextHash);
    }
    applyRoute(route);
  }

  async function fetchJson(path) {
    const response = await fetch(path);
    if (!response.ok) throw new Error(`Falha ao carregar ${path} (${response.status})`);
    return response.json();
  }

  async function getChapter(bookId, chapter) {
    const key = `${bookId}/${chapter}`;
    if (!chapterCache.has(key)) {
      chapterCache.set(key, fetchJson(`data/${bookId}/${chapter}.json`).catch((error) => {
        chapterCache.delete(key);
        throw error;
      }));
    }
    return chapterCache.get(key);
  }

  async function getIntroduction(bookId) {
    if (!introductionCache.has(bookId)) {
      introductionCache.set(
        bookId,
        fetchJson(`data/${bookId}/introducao.json`).catch((error) => {
          introductionCache.delete(bookId);
          throw error;
        }),
      );
    }
    return introductionCache.get(bookId);
  }

  function populateBookOptions() {
    elements.book.replaceChildren(...state.catalog.books.map((book) => {
      const option = document.createElement("option");
      option.value = book.id;
      option.textContent = displayBookName(book);
      return option;
    }));
  }

  function populateChapterOptions(book, selectedChapter) {
    elements.chapter.replaceChildren(...book.chapters.map((chapter) => {
      const option = document.createElement("option");
      option.value = chapter.number;
      option.textContent = chapter.number;
      option.selected = chapter.number === selectedChapter;
      return option;
    }));
  }

  function populateVerseOptions(verses, selectedVerse) {
    const all = document.createElement("option");
    all.value = "";
    all.textContent = state.language === "en" ? "All" : "Todos";
    all.selected = !selectedVerse;
    const options = verses.map((verse) => {
      const option = document.createElement("option");
      option.value = verse.number;
      option.textContent = verse.number;
      option.selected = verse.number === selectedVerse;
      return option;
    });
    elements.verse.replaceChildren(all, ...options);
  }

  function showLoading(route) {
    const book = bookById(route.bookId);
    elements.eyebrow.textContent = `${displayBookName(book)} · ${bibleVersionName()}`;
    elements.title.innerHTML = '<span class="loading-line title-line"></span>';
    elements.summary.innerHTML = '<span class="loading-line"></span><span class="loading-line short"></span>';
    elements.status.textContent = "Carregando…";
    elements.verses.innerHTML = `
      <div class="verse-skeleton"><span></span><p></p><p></p></div>
      <div class="verse-skeleton"><span></span><p></p><p></p></div>
      <div class="verse-skeleton"><span></span><p></p></div>`;
    elements.extras.hidden = true;
    elements.notice.hidden = true;
    elements.previous.disabled = true;
    elements.next.disabled = true;
  }

  function showError(error) {
    elements.title.textContent = "Não foi possível abrir o capítulo";
    elements.summary.textContent = "Confira se o site foi iniciado por um servidor local e tente novamente.";
    elements.verses.replaceChildren();
    elements.notice.hidden = false;
    elements.notice.innerHTML = `${escapeHtml(error.message)} <button class="text-button" type="button">Tentar novamente</button>`;
    elements.notice.querySelector("button").addEventListener("click", () => applyRoute(state.route, { force: true }));
    elements.status.textContent = "Erro ao carregar";
  }

  async function applyRoute(route, { force = false } = {}) {
    const normalized = normalizeRoute(route);
    const chapterChanged = force
      || !state.route
      || state.route.bookId !== normalized.bookId
      || state.route.chapter !== normalized.chapter;
    state.route = normalized;

    const book = bookById(normalized.bookId);
    elements.book.value = normalized.bookId;
    populateChapterOptions(book, normalized.chapter);

    if (!chapterChanged && state.chapterData) {
      populateVerseOptions(state.chapterData.verses, normalized.verse);
      selectVerse(normalized.verse, true);
      return;
    }

    const requestId = ++state.requestId;
    showLoading(normalized);
    elements.introductionButton.hidden = !book.hasIntroduction;

    try {
      const data = await getChapter(normalized.bookId, normalized.chapter);
      if (requestId !== state.requestId) return;
      state.chapterData = data;
      renderChapter(data, normalized);
      prefetchNeighbors(normalized);
    } catch (error) {
      if (requestId === state.requestId) showError(error);
    }
  }

  function normalizeRoute(route) {
    const book = bookById(route.bookId) || state.catalog.books[0];
    const chapter = Math.min(Math.max(Number(route.chapter) || 1, 1), book.chapters.length);
    const verseLimit = book.chapters[chapter - 1].verses;
    const requestedVerse = Number(route.verse);
    const verse = Number.isInteger(requestedVerse) && requestedVerse >= 1 && requestedVerse <= verseLimit
      ? requestedVerse
      : null;
    return { bookId: book.id, chapter, verse };
  }

  function renderChapter(data, route) {
    const verses = visibleVerses(data.verses);
    if (route.verse && !verses.some((verse) => verse.number === route.verse)) {
      route = { ...route, verse: null };
      state.route = route;
      history.replaceState(null, "", routeHash(route));
    }

    const commentsByVerse = new Map();
    for (const comment of data.comments) {
      for (const verse of comment.verses) {
        if (!commentsByVerse.has(verse)) commentsByVerse.set(verse, []);
        commentsByVerse.get(verse).push(comment);
      }
    }

    const imagesByVerse = new Map();
    for (const image of data.images || []) {
      for (const verse of image.verses || []) {
        if (!imagesByVerse.has(verse)) imagesByVerse.set(verse, []);
        imagesByVerse.get(verse).push(image);
      }
    }

    const visibleNumbers = new Set(verses.map((verse) => verse.number));
    const commentedCount = [...commentsByVerse.keys()].filter((verse) => visibleNumbers.has(verse)).length;
    const bookName = displayBookName(data.book);
    elements.eyebrow.textContent = `${bookName} · ${bibleVersionName()}`;
    elements.title.textContent = `${bookName} ${data.chapter}`;
    elements.summary.textContent = localized(
      data.summary,
      state.language === "pt" ? "Comentário versículo por versículo." : "Verse-by-verse commentary.",
    );
    elements.status.textContent = state.language === "en"
      ? `${commentedCount} of ${verses.length} commented`
      : `${commentedCount} de ${verses.length} comentados`;
    elements.notice.hidden = false;
    elements.notice.textContent = state.language === "pt"
      ? "Versículos em português · Comentários traduzidos para português"
      : "King James Version (KJV) · Original English commentary";
    document.title = `${bookName} ${data.chapter}${route.verse ? `:${route.verse}` : ""} · Bíblia Comentada`;

    const fragment = document.createDocumentFragment();
    for (const verse of verses) {
      const node = elements.verseTemplate.content.firstElementChild.cloneNode(true);
      const number = node.querySelector(".verse-number");
      const text = node.querySelector(".verse-text");
      const details = node.querySelector(".commentary");
      const commentaryContent = node.querySelector(".commentary-content");
      const comments = commentsByVerse.get(verse.number) || [];
      const images = imagesByVerse.get(verse.number) || [];

      node.id = `versiculo-${verse.number}`;
      node.dataset.verse = verse.number;
      number.textContent = verse.number;
      number.href = routeHash({ ...route, verse: verse.number });
      number.setAttribute("aria-label", `${bookName} ${data.chapter}:${verse.number}`);
      text.textContent = verseText(verse.text);

      if (comments.length || images.length) {
        details.querySelector(".commentary-meta").textContent = commentaryMeta(comments, images);
        renderCommentary(commentaryContent, comments, images);
        details.addEventListener("toggle", () => {
          if (details.dataset.languageRefresh) {
            delete details.dataset.languageRefresh;
            return;
          }
          if (details.open && state.route?.verse !== verse.number) {
            navigate({ ...state.route, verse: verse.number }, { replace: true });
          }
        });
      } else {
        details.remove();
      }

      fragment.append(node);
    }
    elements.verses.replaceChildren(fragment);
    populateVerseOptions(verses, route.verse);
    renderExtras(data.extras || []);
    renderChapterNavigation(route);
    selectVerse(route.verse, true);
  }

  function commentaryMeta(comments, images) {
    const parts = [];
    if (comments.length) {
      parts.push(state.language === "en"
        ? pluralize(comments.length, "entry", "entries")
        : pluralize(comments.length, "entrada", "entradas"));
    }
    if (images.length) {
      parts.push(state.language === "en"
        ? pluralize(images.length, "image", "images")
        : pluralize(images.length, "imagem", "imagens"));
    }
    return parts.join(" · ");
  }

  function renderCommentary(container, comments, images) {
    const fragment = document.createDocumentFragment();
    for (const image of images) fragment.append(createFigure(image, "comment-figure"));

    for (const comment of comments) {
      const section = document.createElement("section");
      section.className = "comment-entry";
      const body = document.createElement("div");
      body.className = "comment-body";
      body.innerHTML = localized(comment.html);
      section.append(body);
      fragment.append(section);
    }
    container.replaceChildren(fragment);
  }

  function createFigure(image, className) {
    const figure = document.createElement("figure");
    figure.className = className;
    const img = document.createElement("img");
    img.src = image.src;
    img.alt = localized(image.alt);
    img.loading = "lazy";
    img.decoding = "async";
    const caption = document.createElement("figcaption");
    caption.textContent = localized(image.caption);
    figure.append(img, caption);
    return figure;
  }

  function renderExtras(extras) {
    if (!extras.length) {
      elements.extras.hidden = true;
      elements.extraSections.replaceChildren();
      return;
    }

    const fragment = document.createDocumentFragment();
    for (const extra of extras) {
      const details = document.createElement("details");
      details.className = "extra-section";
      const summary = document.createElement("summary");
      summary.textContent = localized(extra.title);
      const content = document.createElement("div");
      content.className = "extra-content prose";
      content.innerHTML = localized(extra.html);
      details.append(summary, content);
      fragment.append(details);
    }
    elements.extraSections.replaceChildren(fragment);
    elements.extras.hidden = false;
  }

  function selectVerse(verseNumber, scroll) {
    for (const verse of elements.verses.querySelectorAll(".verse")) {
      const selected = Number(verse.dataset.verse) === verseNumber;
      verse.classList.toggle("is-selected", selected);
      if (selected) verse.setAttribute("aria-current", "true");
      else verse.removeAttribute("aria-current");
    }
    elements.verse.value = verseNumber || "";
    if (verseNumber && scroll) {
      requestAnimationFrame(() => {
        requestAnimationFrame(() => {
          document.querySelector(`#versiculo-${verseNumber}`)?.scrollIntoView({ block: "start" });
        });
      });
    } else if (!verseNumber && scroll && state.route) {
      document.querySelector("#chapterHero")?.scrollIntoView({ block: "start" });
    }
  }

  function flatChapters() {
    return state.catalog.books.flatMap((book) => book.chapters.map((chapter) => ({
      bookId: book.id,
      bookName: displayBookName(book),
      chapter: chapter.number,
    })));
  }

  function chapterNeighbor(route, offset) {
    const chapters = flatChapters();
    const index = chapters.findIndex((item) => item.bookId === route.bookId && item.chapter === route.chapter);
    return chapters[index + offset] || null;
  }

  function renderChapterNavigation(route) {
    const previous = chapterNeighbor(route, -1);
    const next = chapterNeighbor(route, 1);
    configureNavButton(elements.previous, previous);
    configureNavButton(elements.next, next);
  }

  function configureNavButton(button, target) {
    button.disabled = !target;
    button.querySelector("strong").textContent = target ? `${target.bookName} ${target.chapter}` : "—";
    button.onclick = target
      ? () => navigate({ bookId: target.bookId, chapter: target.chapter, verse: null })
      : null;
  }

  function prefetchNeighbors(route) {
    const work = () => {
      for (const offset of [-1, 1]) {
        const neighbor = chapterNeighbor(route, offset);
        if (neighbor) getChapter(neighbor.bookId, neighbor.chapter).catch(() => {});
      }
    };
    if ("requestIdleCallback" in window) requestIdleCallback(work, { timeout: 1800 });
    else setTimeout(work, 400);
  }

  async function openIntroduction() {
    const book = bookById(state.route.bookId);
    elements.introductionTitle.textContent = state.language === "pt"
      ? `Introdução a ${displayBookName(book)}`
      : `Introduction to ${displayBookName(book)}`;
    elements.introductionContent.innerHTML = '<p><span class="loading-line"></span></p>';
    elements.introductionDialog.showModal();
    try {
      const introduction = await getIntroduction(book.id);
      renderIntroduction(introduction);
    } catch (error) {
      elements.introductionContent.textContent = error.message;
    }
  }

  function renderIntroduction(introduction) {
    const wrapper = document.createElement("div");
    wrapper.innerHTML = localized(introduction.html);
    const images = introduction.images || [];
    if (images[0]) wrapper.prepend(createFigure(images[0], "intro-figure featured"));
    if (images.length > 1) {
      const gallery = document.createElement("div");
      gallery.className = "intro-gallery";
      for (const image of images.slice(1)) {
        gallery.append(createFigure(image, "intro-figure"));
      }
      wrapper.append(gallery);
    }
    elements.introductionContent.replaceChildren(...wrapper.childNodes);
  }

  function setLanguage(language, { render = true } = {}) {
    state.language = language === "en" ? "en" : "pt";
    localStorage.setItem("biblia-comment-language", state.language);
    document.documentElement.dataset.commentLanguage = state.language;
    document.documentElement.lang = state.language === "en" ? "en" : "pt-BR";
    elements.languageButton.setAttribute(
      "aria-label",
      state.language === "pt" ? "Mudar textos para inglês" : "Mudar textos para português",
    );
    for (const item of elements.languageButton.querySelectorAll("[data-language]")) {
      item.classList.toggle("is-active", item.dataset.language === state.language);
    }
    if (!render || !state.catalog) return;

    const selectedBook = elements.book.value;
    populateBookOptions();
    elements.book.value = selectedBook;
    if (state.chapterData && state.route) {
      const opened = new Set(
        [...elements.verses.querySelectorAll(".verse")]
          .filter((verse) => verse.querySelector(".commentary")?.open)
          .map((verse) => Number(verse.dataset.verse)),
      );
      renderChapter(state.chapterData, state.route);
      for (const verse of elements.verses.querySelectorAll(".verse")) {
        const details = verse.querySelector(".commentary");
        if (details && opened.has(Number(verse.dataset.verse))) {
          details.dataset.languageRefresh = "true";
          details.open = true;
        }
      }
    }
    if (elements.introductionDialog.open) {
      getIntroduction(state.route.bookId).then(renderIntroduction).catch(() => {});
      const book = bookById(state.route.bookId);
      elements.introductionTitle.textContent = state.language === "pt"
        ? `Introdução a ${displayBookName(book)}`
        : `Introduction to ${displayBookName(book)}`;
    }
  }

  function setTheme(theme) {
    document.documentElement.dataset.theme = theme;
    localStorage.setItem("biblia-theme", theme);
    const dark = theme === "dark";
    elements.themeButton.setAttribute("aria-label", dark ? "Ativar tema claro" : "Ativar tema escuro");
    document.querySelectorAll('meta[name="theme-color"]').forEach((meta) => {
      meta.content = dark ? "#111110" : "#f7f7f4";
    });
    try {
      window.BibliaAndroid?.setDarkMode(dark);
    } catch (error) {
      console.warn("Não foi possível sincronizar as barras do sistema.", error);
    }
  }

  function wireEvents() {
    elements.book.addEventListener("change", () => {
      navigate({ bookId: elements.book.value, chapter: 1, verse: null });
    });
    elements.chapter.addEventListener("change", () => {
      navigate({ bookId: elements.book.value, chapter: Number(elements.chapter.value), verse: null });
    });
    elements.verse.addEventListener("change", () => {
      navigate({ ...state.route, verse: Number(elements.verse.value) || null }, { replace: true });
    });
    elements.introductionButton.addEventListener("click", openIntroduction);
    elements.aboutButton.addEventListener("click", () => elements.aboutDialog.showModal());
    elements.footerAboutButton.addEventListener("click", () => elements.aboutDialog.showModal());
    elements.themeButton.addEventListener("click", () => {
      const next = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
      setTheme(next);
    });
    elements.languageButton.addEventListener("click", () => {
      setLanguage(state.language === "pt" ? "en" : "pt");
    });

    document.querySelectorAll("dialog").forEach((dialog) => {
      dialog.querySelector(".dialog-close").addEventListener("click", () => dialog.close());
      dialog.addEventListener("click", (event) => {
        if (event.target === dialog) dialog.close();
      });
    });

    window.addEventListener("popstate", () => applyRoute(routeFromLocation()));
    window.addEventListener("hashchange", () => applyRoute(routeFromLocation()));
  }

  async function init() {
    wireEvents();
    setTheme(document.documentElement.dataset.theme || "light");
    setLanguage(state.language, { render: false });
    try {
      state.catalog = await fetchJson("data/catalog.json");
      populateBookOptions();
      const initialRoute = routeFromLocation();
      if (location.hash !== routeHash(initialRoute)) history.replaceState(null, "", routeHash(initialRoute));
      await applyRoute(initialRoute);
    } catch (error) {
      showError(error);
    }

    if (
      "serviceWorker" in navigator
      && location.protocol.startsWith("http")
      && location.hostname !== "appassets.androidplatform.net"
    ) {
      navigator.serviceWorker.register("sw.js").catch(() => {});
    }
  }

  init();
})();
