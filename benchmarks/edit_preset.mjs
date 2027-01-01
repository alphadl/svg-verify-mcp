// Run on a fresh output directory, using the same SVGO checkout as optimize.mjs.
import fs from 'node:fs';
import {resolve} from 'node:path';
import {pathToFileURL} from 'node:url';

const [checkout, corpus, out] = process.argv.slice(2);
const {optimize} = await import(pathToFileURL(resolve(checkout, 'lib/svgo-node.js')));
const overrides = {
  cleanupIds: false,
  mergePaths: false,
  collapseGroups: false,
  convertShapeToPath: false,
  removeEmptyText: false,
};
const dir = new URL('../docs/audit/', import.meta.url);
fs.mkdirSync(out);
for (const part of fs.readdirSync(dir).filter(n => /^part-\d+\.json$/.test(n))) {
  for (const row of JSON.parse(fs.readFileSync(new URL(part, dir)))) {
    if (row.findings.length && row.counts.every(n => n === 0)) {
      const name = row.id + '.svg';
      const svg = fs.readFileSync(resolve(corpus, name), 'utf8');
      const plugins = [{name: 'preset-default', params: {overrides}}];
      fs.writeFileSync(resolve(out, name), optimize(svg, {plugins}).data);
    }
  }
}
