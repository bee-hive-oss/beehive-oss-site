(function () {
  "use strict";

  var form = document.getElementById("contact-form");
  var status = document.getElementById("contact-status");
  if (!form || !status) {
    return;
  }

  function showStatus(message, isError) {
    status.textContent = message;
    status.hidden = false;
    status.classList.remove("contact-status-ok", "contact-status-error");
    status.classList.add(isError ? "contact-status-error" : "contact-status-ok");
  }

  form.addEventListener("submit", function (event) {
    event.preventDefault();
    if (!form.reportValidity()) {
      return;
    }

    var submit = form.querySelector(".contact-submit");
    if (submit) {
      submit.disabled = true;
    }
    showStatus("Sending...", false);

    var body = new FormData(form);
    fetch("/api/contact", {
      method: "POST",
      body: body,
      headers: { Accept: "application/json" },
    })
      .then(function (response) {
        return response.json().then(function (data) {
          return { response: response, data: data };
        });
      })
      .then(function (result) {
        if (result.data && result.data.ok) {
          form.reset();
          showStatus("Thanks. Your message was sent.", false);
          return;
        }
        var err =
          (result.data && result.data.error) ||
          "Something went wrong. Try again later.";
        showStatus(err, true);
      })
      .catch(function () {
        showStatus("Something went wrong. Try again later.", true);
      })
      .finally(function () {
        if (submit) {
          submit.disabled = false;
        }
      });
  });
})();
