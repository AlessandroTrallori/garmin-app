// Il secondo motore: vive solo durante una ricerca di percorsi e non salva niente da sé.
import { loadPyodide } from "./py/pyodide.mjs";

self.onmessage = async ({ data: { richiesta, file } }) => {
  try {
    const py = await loadPyodide({ indexURL: new URL("./py/", import.meta.url).href });
    py.unpackArchive(await (await fetch("app.zip")).arrayBuffer(), "zip", { extractDir: "/app" });
    py.FS.mkdirTree("/dati");
    for (const [nome, dati] of Object.entries(file)) py.FS.writeFile(`/dati/${nome}`, dati);
    await py.runPythonAsync("import sys; sys.path.insert(0, '/app')");
    const errore = py.pyimport("ponte").cerca(richiesta, (fase) => self.postMessage({ fase }));
    const leggi = (nome) => { try { return py.FS.readFile(`/dati/${nome}`); } catch { return new Uint8Array(); } };
    self.postMessage({ errore, percorsi: leggi("esplora.db"), mappe: leggi("mappe.db") });
  } catch (errore) {
    console.error(String(errore?.message ?? errore).slice(-600));
    self.postMessage({ errore: "La ricerca si è interrotta. Riprova." });
  }
};
