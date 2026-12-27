// The API sleeps when nobody uses it: wake it up while the person fills in the form.
fetch("health").catch(() => {}); // if it fails, the search shows the message

// Imported here so that a failed download also shows the error message.
import("./app.js").then(({ start }) => start()).catch((error) => {
  console.error(error);
  document.body.classList.remove("quiet");
  document.getElementById("status").textContent =
    "Não foi possível carregar o mapa. Verifique sua conexão e recarregue a página.";
});
