// SmartRecall frontend behavior. Plain vanilla JavaScript, no libraries.

document.addEventListener("DOMContentLoaded", function () {
  initGenerateForm();
  initFlipStudy();
});

// Home page: live character count, and a loading state while Gemini works.
function initGenerateForm() {
  var textarea = document.getElementById("text");
  var counter = document.getElementById("char-count");
  var button = document.getElementById("generate-btn");
  if (!textarea || !counter) return;

  function updateCount() {
    counter.textContent = textarea.value.length + " / " + textarea.maxLength;
  }
  textarea.addEventListener("input", updateCount);
  updateCount();

  textarea.form.addEventListener("submit", function () {
    if (button) {
      button.disabled = true;
      button.textContent = "Generating...";
    }
  });
}

// Study page: show one card at a time, flip it, move through the deck.
function initFlipStudy() {
  var study = document.getElementById("study");
  if (!study) return;

  var cards = Array.prototype.slice.call(study.querySelectorAll(".flip-card"));
  var total = cards.length;
  var current = 0;

  var prevBtn = document.getElementById("prev-btn");
  var nextBtn = document.getElementById("next-btn");
  var flipBtn = document.getElementById("flip-btn");
  var restartBtn = document.getElementById("restart-btn");
  var progressBar = document.getElementById("progress-bar");
  var progressText = document.getElementById("progress-text");
  var done = document.getElementById("done");
  var controls = prevBtn.parentNode;  // the Previous / Show answer / Next row
  var hint = study.querySelector(".hint");
  var rating = document.getElementById("rating");
  var ratingError = document.getElementById("rating-error");

  function isFlipped() {
    return cards[current].classList.contains("is-flipped");
  }

  function render() {
    cards.forEach(function (card, i) {
      card.classList.toggle("is-hidden", i !== current);
      if (i !== current) card.classList.remove("is-flipped");
    });
    progressText.textContent = "Card " + (current + 1) + " of " + total;
    progressBar.style.width = ((current + 1) / total) * 100 + "%";
    prevBtn.disabled = current === 0;
    nextBtn.textContent = current === total - 1 ? "Finish" : "Next →";
    flipBtn.textContent = "Show answer";
    updateRating();
  }

  // The Easy / Medium / Hard buttons appear once the answer is showing.
  function updateRating() {
    if (!rating) return;
    rating.classList.toggle("is-hidden", !isFlipped());
    ratingError.classList.add("is-hidden");
  }

  // Save the rating (spaced repetition), then move on to the next card.
  function rate(level) {
    var buttons = rating.querySelectorAll("[data-rating]");
    buttons.forEach(function (b) { b.disabled = true; });
    fetch("/card/" + cards[current].dataset.cardId + "/rate", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ rating: level })
    })
      .then(function (response) {
        return response.json().then(function (data) {
          if (!response.ok) throw new Error(data.error || "Could not save your rating.");
        });
      })
      .then(function () { next(); })
      .catch(function (err) {
        ratingError.textContent = err.message;
        ratingError.classList.remove("is-hidden");
      })
      .then(function () { buttons.forEach(function (b) { b.disabled = false; }); });
  }

  function flip() {
    var card = cards[current];
    card.classList.toggle("is-flipped");
    flipBtn.textContent = isFlipped() ? "Show question" : "Show answer";
    updateRating();
  }

  function next() {
    if (current < total - 1) {
      current += 1;
      render();
    } else {
      showDone(true);
    }
  }

  function prev() {
    if (current > 0) {
      current -= 1;
      render();
    }
  }

  function showDone(isDone) {
    done.classList.toggle("is-hidden", !isDone);
    controls.classList.toggle("is-hidden", isDone);
    if (rating && isDone) rating.classList.add("is-hidden");
    if (hint) hint.classList.toggle("is-hidden", isDone);
    cards.forEach(function (card) { card.parentNode.classList.toggle("is-hidden", isDone); });
  }

  function restart() {
    current = 0;
    showDone(false);
    render();
  }

  cards.forEach(function (card) { card.addEventListener("click", flip); });
  flipBtn.addEventListener("click", flip);
  nextBtn.addEventListener("click", next);
  prevBtn.addEventListener("click", prev);
  restartBtn.addEventListener("click", restart);
  if (rating) {
    rating.querySelectorAll("[data-rating]").forEach(function (button) {
      button.addEventListener("click", function () { rate(button.dataset.rating); });
    });
  }

  // After a mouse click, release focus from the button so Space flips the
  // card instead of pressing the button again. Keyboard use is unaffected.
  [flipBtn, nextBtn, prevBtn].forEach(function (btn) {
    btn.addEventListener("click", function (event) {
      if (event.detail > 0) btn.blur();
    });
  });

  document.addEventListener("keydown", function (event) {
    if (!done.classList.contains("is-hidden")) return;
    // Let focused buttons and links handle Space/Enter themselves.
    var tag = event.target.tagName;
    if ((event.key === " " || event.key === "Enter") && (tag === "BUTTON" || tag === "A")) return;
    if (event.key === " " || event.key === "Enter") {
      event.preventDefault();
      flip();
    } else if (event.key === "ArrowRight") {
      next();
    } else if (event.key === "ArrowLeft") {
      prev();
    }
  });

  render();
}
