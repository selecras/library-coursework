const idUsernameChoices = document.querySelectorAll(
    'input[name="mode"]'
);
const inputText = document.getElementById("reader_search");
const inputLabel = document.getElementById("id_username_label");
const searchResults = document.getElementById("search-results");
const pageInfo = document.getElementById("page-info");
const nextPageBtn = document.getElementById('next-page');
const prevPageBtn = document.getElementById("prev-page");
const searchPagination = document.getElementById("search-pagination")
let currentPage = 1;
let searchController = null;


function changeChoice() {
    const choice = document.querySelector(
        'input[name="mode"]:checked'
    ).value;

    if (choice === "id") {
        inputLabel.textContent = "Введите ID:";
    } else {
        inputLabel.textContent = "Введите юзернейм:";
    }
}

async function searchUsers() {
    const inputTextContent = inputText.value;
    const choice = document.querySelector(
        'input[name="mode"]:checked'
    ).value;

    const params = new URLSearchParams({
        mode: choice,
        reader_search: inputTextContent,
        page: currentPage
    });

    searchController?.abort()
    searchController = new AbortController()

    const response = await fetch(`/api/readers?${params}`, {
        signal: searchController.signal
    });

    if (!response.ok) {
        throw new Error(`HTTP ${response.status}`)
    }

    return await response.json();
}


function debounce(callee, timeoutMs) {
    let timer;

    function perform(...args) {
        clearTimeout(timer);
        timer = setTimeout(() => callee(...args), timeoutMs);
    }

    perform.cancel = () => clearTimeout(timer);

    return perform;
}


async function renderUsers() {
    let data;
    try {
        data = await searchUsers();
    } catch (error) {
        if (error.name === "AbortError") {
            return;
        }
        console.error(error);
        searchResults.replaceChildren();
        searchResults.textContent = "Не удалось загрузить пользователей";
        searchPagination.hidden = true;

        return;
    }

    searchResults.replaceChildren();

    if (!data["success"]) {
        const item = document.createElement("div");
        item.textContent = "Ошибка получения данных";
        searchResults.append(item);
        searchPagination.hidden = true;
        return;
    }


    const pagesTotal = data["pages_total"];

    searchPagination.hidden = pagesTotal < 1;
    nextPageBtn.disabled = currentPage >= pagesTotal;
    prevPageBtn.disabled = currentPage <= 1;

    pageInfo.textContent = `Страница ${currentPage} из ${pagesTotal}`;
    const users = data["users"];

    if (users.length === 0) {
        searchPagination.hidden = true;
        return;
    }

    for (const user of users) {
        const details = document.createElement("details");
        const summary = document.createElement("summary");
        const content = document.createElement("div");
        let data;

        details.addEventListener("toggle", async () => {
            if (!details.open) return;
            try {
                const response = await fetch(`/api/readers/${user.user_id}/loans`);
                if (!response.ok) {
                    throw new Error(`HTTP ${response.status}`)
                }
                data = await response.json()
            } catch (error) {
                content.textContent = "Не удалось загрузить выдачи";
                console.error(error);
                return;
            }

            content.replaceChildren();
            if (!data.success) {
                content.textContent = "Не удалось загрузить выдачи";
                return;
            }

            if (data.loaned.length === 0) {
                content.textContent = "Нет активных выдач";
            }

            for (const loan of data.loaned) {
                const loanItem = document.createElement("div");
                loanItem.textContent = `№${loan.loan_id} — ${loan.name}, ${loan.author}`;

                content.append(loanItem)
            }

        });

        details.name = "readers";

        summary.textContent = `${user.user_id} -- ${user.username}`;

        details.append(summary, content)
        searchResults.append(details);
    }
}

idUsernameChoices.forEach(function (radio) {
   radio.addEventListener("change", () => {
       currentPage = 1;
       changeChoice();
       renderUsers();
   });
});

const debouncedRender = debounce(renderUsers, 300);

inputText.addEventListener("input", () => {
    searchController?.abort();
    debouncedRender.cancel();
    currentPage = 1;

    if (!inputText.value.trim()) {
        searchResults.replaceChildren();
        searchPagination.hidden = true;
        return;
    }

    debouncedRender();
});

nextPageBtn.addEventListener("click", () => {
    currentPage++;
    renderUsers();
});

prevPageBtn.addEventListener("click", () => {
    currentPage--;
    renderUsers();
});
changeChoice();
