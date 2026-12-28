document.addEventListener("DOMContentLoaded", function () {

    // Confirm before logout
    document.querySelectorAll(".logout-link").forEach(function (link) {
        link.addEventListener("click", function (event) {
            if (!confirm("Are you sure you want to logout?")) {
                event.preventDefault();
            }
        });
    });

    // Password visibility
    document.querySelectorAll("[data-toggle-password]").forEach(function (button) {
        button.addEventListener("click", function () {
            const input = document.getElementById(
                button.dataset.togglePassword
            );

            if (input) {
                input.type = input.type === "password" ? "text" : "password";
            }
        });
    });

    // Roadmap completion
    document.querySelectorAll(".roadmap-checkbox").forEach(function (checkbox) {
        checkbox.addEventListener("change", function () {
            const form = checkbox.closest("form");
            const hidden = form.querySelector('input[name="completed"]');

            hidden.value = checkbox.checked ? "1" : "0";
            form.submit();
        });
    });

    // Assessment progress
    const assessmentForm = document.getElementById("assessment-form");

    if (assessmentForm) {
        const questions = assessmentForm.querySelectorAll(".question-card");
        const progress = document.getElementById("assessment-progress");

        function updateProgress() {
            const answered = assessmentForm.querySelectorAll(
                'input[type="radio"]:checked'
            ).length;

            const percentage = questions.length
                ? (answered / questions.length) * 100
                : 0;

            if (progress) {
                progress.style.width = percentage + "%";
            }
        }

        assessmentForm.addEventListener("change", updateProgress);

        assessmentForm.addEventListener("submit", function (event) {
            const unanswered = [];

            questions.forEach(function (question, index) {
                if (!question.querySelector('input[type="radio"]:checked')) {
                    unanswered.push(index + 1);
                }
            });

            if (unanswered.length > 0) {
                event.preventDefault();
                alert(
                    "Please answer all questions. Unanswered question numbers: " +
                    unanswered.join(", ")
                );
                questions[unanswered[0] - 1].scrollIntoView({
                    behavior: "smooth",
                    block: "center"
                });
            }
        });
    }

});