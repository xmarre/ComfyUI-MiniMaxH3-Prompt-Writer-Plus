import { deleteBrief, getBrief, listBriefs, saveBrief } from "./api/h3studio.js";

export function openBriefLibrary(editor) {
  const dialog = document.createElement("dialog");
  dialog.className = "h3ps-library";
  dialog.setAttribute("aria-label", "Creative brief library");
  dialog.innerHTML = `
    <header><strong>Creative brief library</strong><button data-close>Close</button></header>
    <fieldset>
      <form><input aria-label="New brief name" placeholder="New brief name" maxlength="160" required>
        <button data-create>Save current as new</button></form>
      <section>
        <div>
          <header><input type="search" aria-label="Search briefs" placeholder="Search names and text" maxlength="256" autofocus>
            <select aria-label="Sort briefs"><option value="recent">Recent</option><option value="name">A–Z</option></select></header>
          <div data-results></div>
          <footer><button data-prev>Previous</button><input data-page type="number" aria-label="Page" min="1"><small data-range></small><button data-next>Next</button></footer>
        </div>
        <div>
          <input data-name aria-label="Selected brief name" maxlength="160" placeholder="Select a saved brief">
          <textarea aria-label="Saved text" readonly placeholder="Preview saved text here before loading it."></textarea>
          <footer><button data-load>Load</button><button data-rename>Rename</button>
            <button data-update>Overwrite with current</button><button data-delete>Delete</button></footer>
        </div>
      </section>
    </fieldset>
    <div role="status"></div>`;
  const find = (selector) => dialog.querySelector(selector);
  const search = find("[type=search]");
  const sort = find("select");
  const results = find("[data-results]");
  const page = find("[data-page]");
  const name = find("[data-name]");
  const status = find("[role=status]");
  const newName = find("form input");
  let offset = 0;
  let selected;
  let sequence = 0;
  let timer;
  const limit = 25;

  function select(entry) {
    selected = entry;
    name.value = entry?.name ?? "";
    find("textarea").value = entry?.creative_brief ?? "";
    for (const control of dialog.querySelectorAll("[data-name],[data-load],[data-rename],[data-update],[data-delete]")) {
      control.disabled = !entry;
    }
    for (const button of results.children) {
      button.setAttribute("aria-pressed", String(button.dataset.id === entry?.id));
    }
  }

  async function preview(id) {
    const ticket = ++sequence;
    select(null);
    status.textContent = "Loading…";
    try {
      const entry = await getBrief(id);
      if (ticket !== sequence) return;
      select(entry);
      status.textContent = "Updated " + new Date(entry.updated_at).toLocaleString();
    } catch (error) {
      if (ticket === sequence) status.textContent = error.message;
    }
  }

  function refresh(start, delay = 0, message = "") {
    clearTimeout(timer);
    const ticket = ++sequence;
    select(null);
    results.replaceChildren();
    page.disabled = true;
    find("[data-prev]").disabled = find("[data-next]").disabled = true;
    find("[data-range]").textContent = "";
    status.textContent = "Searching…";
    timer = setTimeout(async () => {
      try {
        const { items, total } = await listBriefs({ q: search.value, sort: sort.value, offset: start, limit });
        if (ticket !== sequence) return;
        if (start && start >= total) return refresh(Math.max(0, Math.ceil(total / limit) - 1) * limit, 0, message);
        offset = start;
        for (const item of items) {
          const button = document.createElement("button");
          button.dataset.id = item.id;
          button.title = item.name;
          const title = document.createElement("strong");
          title.textContent = item.name;
          const snippet = document.createElement("small");
          snippet.textContent = item.preview;
          button.append(title, snippet);
          button.onclick = () => preview(item.id);
          results.append(button);
        }
        results.scrollTop = 0;
        page.max = Math.max(1, Math.ceil(total / limit));
        page.value = 1 + start / limit;
        page.disabled = total <= limit;
        find("[data-prev]").disabled = !start;
        find("[data-next]").disabled = start + limit >= total;
        find("[data-range]").textContent = total ? `${start + 1}–${start + items.length} of ${total}` : "No results";
        status.textContent = message || (total ? "" : "No matching briefs.");
      } catch (error) {
        if (ticket === sequence) status.textContent = error.message;
      }
    }, delay);
  }

  async function write(action) {
    const entry = selected;
    const creating = action === "create";
    if (action === "delete" && !confirm(`Delete “${entry.name}” permanently?`)) return;
    if (action === "update" && !confirm(`Replace “${entry.name}” with the current editor text?`)) return;
    const fields = find("fieldset");
    fields.disabled = true;
    find("[data-close]").disabled = true;
    clearTimeout(timer);
    ++sequence;
    status.textContent = "Saving…";
    try {
      if (action === "delete") {
        await deleteBrief(entry.id, entry.revision);
        refresh(offset, 0, "Deleted.");
      } else {
        const saved = await saveBrief({
          name: creating ? newName.value : action === "rename" ? name.value : entry.name,
          creative_brief: action === "rename" ? entry.creative_brief : editor.value,
          revision: creating ? undefined : entry.revision,
        }, creating ? undefined : entry.id);
        if (creating) newName.value = "";
        search.value = "";
        sort.value = "recent";
        refresh(0, 0, `Saved “${saved.name}”.`);
      }
    } catch (error) {
      if (creating && !results.children.length) refresh(offset, 0, error.message);
      else status.textContent = error.message;
    } finally {
      fields.disabled = false;
      find("[data-close]").disabled = false;
    }
  }

  search.oninput = () => refresh(0, 200);
  page.onchange = () => {
    if (page.value && page.validity.valid) refresh((Number(page.value) - 1) * limit);
    else page.value = 1 + offset / limit;
  };
  page.onkeydown = (event) => {
    if (event.key === "Enter") page.blur();
  };
  sort.onchange = () => refresh(0);
  find("[data-prev]").onclick = () => refresh(offset - limit);
  find("[data-next]").onclick = () => refresh(offset + limit);
  find("form").onsubmit = (event) => {
    event.preventDefault();
    write("create");
  };
  for (const action of ["rename", "update", "delete"]) {
    find(`[data-${action}]`).onclick = () => write(action);
  }
  find("[data-load]").onclick = () => {
    if (editor.value && editor.value !== selected.creative_brief && !confirm("Replace the current creative brief? Unsaved edits will be lost.")) return;
    editor.value = selected.creative_brief;
    editor.dispatchEvent(new Event("input", { bubbles: true }));
    dialog.close();
    editor.focus();
  };
  dialog.onkeydown = (event) => event.stopPropagation();
  dialog.oncancel = (event) => {
    if (find("fieldset").disabled) event.preventDefault();
  };
  find("[data-close]").onclick = () => dialog.close();
  dialog.onclose = () => {
    clearTimeout(timer);
    ++sequence;
    dialog.remove();
  };
  document.body.append(dialog);
  dialog.showModal();
  refresh(0);
}
