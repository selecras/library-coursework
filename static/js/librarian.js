const idUsernameChoices = document.querySelectorAll(
    'input[name="mode"]'
);
const inputText = document.getElementById("reader_search");
const inputLabel = document.getElementById("id_username_label");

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
        page: 1
    });

    const response = await fetch(`/api/readers?${params}`);
    const data = await response.json();
    console.log(data);
}


function debounce(callee, timeoutMs) {
    let lastCall;
    let previousCall;
    let lastCallTimer;

    return function perform(...args) {
        previousCall = lastCall;
        lastCall = Date.now();

        if (previousCall && lastCall - previousCall <= timeoutMs) {
            clearTimeout(lastCallTimer);
        }

        lastCallTimer = setTimeout(() => callee(...args), timeoutMs)
    }
}

idUsernameChoices.forEach(function (radio) {
   radio.addEventListener("change", changeChoice);
   radio.addEventListener("change", searchUsers);
});
inputText.addEventListener("input", debounce(searchUsers, 300));
changeChoice();
