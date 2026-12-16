const usernameInput = document.getElementById("username");
const passwordInput = document.getElementById("password");
const passwordRepeatInput = document.getElementById("password_repeat");
const lengthRequirement = document.getElementById("req-length");
const upperRequirement = document.getElementById("req-upper");
const lowerRequirement = document.getElementById("req-lower");
const digitRequirement = document.getElementById("req-digit");
const specialRequirement = document.getElementById("req-special");
const allowedRequirement = document.getElementById("req-allowed");
const registerButton = document.getElementById("register-button");
const passwordMatchText = document.getElementById("password-match");
const registrationForm = document.querySelector(".registration-card form")
const registrationError = document.getElementById("registration-error");

const regex = /^[a-zA-Z0-9_.\-!@#$%^&*()+=\[\];:,<>]+$/;


function validateForm() {
    registrationError.textContent = "";
    const username = usernameInput.value.trim().toLowerCase();
    const password = passwordInput.value;
    const passwordRepeat = passwordRepeatInput.value;

    const validLength = password.length >= 8 && password.length <= 64;
    const validUpper = /[A-Z]/.test(password);
    const validLower = /[a-z]/.test(password);
    const validDigit = /[0-9]/.test(password);
    const validSpecial = /[_.\-!@#$%^&*()+=\[\];:,<>]/.test(password);
    const validAllowed = regex.test(password);
    const validUsername = /^[a-z0-9][a-z0-9_.-]{2,15}$/.test(username);

    lengthRequirement.classList.toggle("valid", validLength);
    upperRequirement.classList.toggle("valid", validUpper);
    lowerRequirement.classList.toggle("valid", validLower);
    digitRequirement.classList.toggle("valid", validDigit);
    specialRequirement.classList.toggle("valid", validSpecial);
    allowedRequirement.classList.toggle("valid", validAllowed);


    const isValid = (
        validLength &&
        validUpper &&
        validLower &&
        validDigit &&
        validSpecial &&
        validAllowed &&
        password === passwordRepeat &&
        validUsername
    );

    registerButton.disabled = !isValid;
}


function passwordMatch() {
    const password = passwordInput.value;
    const passwordRepeat = passwordRepeatInput.value;

    const doesMatch = (password.length > 0 &&
        passwordRepeat.length > 0 &&
        password === passwordRepeat);

    passwordMatchText.classList.toggle("match", doesMatch);

    if (password.length === 0 || passwordRepeat.length === 0) {
        passwordMatchText.textContent = "";
    } else if (doesMatch) {
        passwordMatchText.textContent = "✔ Пароли совпадают";
    } else {
        passwordMatchText.textContent = "❌ Пароли не совпадают";
    }
}


usernameInput.addEventListener("input", validateForm);
passwordInput.addEventListener("input", validateForm);
passwordRepeatInput.addEventListener("input", validateForm);

passwordInput.addEventListener("input", passwordMatch);
passwordRepeatInput.addEventListener("input", passwordMatch);

registrationForm.addEventListener("submit", async function (event) {
    event.preventDefault();
    const formData = new FormData(registrationForm);
    registrationError.textContent = "";


    try {
        registerButton.disabled = true;
        const response = await fetch(registrationForm.action, {
            method: "POST",
            body: formData
        });
        const data = await response.json();
        if (response.ok) {
            window.location.href = data.redirect;
        } else {
            registrationError.textContent = data.message;
        }
    } catch (error) {
        registrationError.textContent = "Не удалось связаться с сервером. Попробуйте позже.";
    } finally {
        validateForm();
    }
});








