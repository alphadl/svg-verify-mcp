// Run with an SVGO checkout with dependencies installed.
import fs from 'node:fs';
import {resolve} from 'node:path';
import {pathToFileURL} from 'node:url';
const [checkout, corpus, out] = process.argv.slice(2);
const {optimize} = await import(pathToFileURL(resolve(checkout, 'lib/svgo-node.js')));
fs.mkdirSync(out);
for (const name of fs.readdirSync(corpus).filter(n => n.endsWith(".svg"))) {
  const svg = fs.readFileSync(resolve(corpus, name), 'utf8');
  fs.writeFileSync(resolve(out, name), optimize(svg).data);
}
