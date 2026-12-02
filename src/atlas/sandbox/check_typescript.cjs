// Trusted syntax-only adapter: no project config, imports, plugins or package scripts execute.
const fs = require('node:fs');
const ts = require('/opt/typescript');
const fileName = process.argv[2];
const result = ts.transpileModule(fs.readFileSync(fileName, 'utf8'), {
  fileName, reportDiagnostics: true,
  compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.CommonJS,
    jsx: ts.JsxEmit.ReactJSX, isolatedModules: true }
});
const errors = (result.diagnostics || []).filter(d => d.category === ts.DiagnosticCategory.Error);
for (const diagnostic of errors) {
  console.error(ts.flattenDiagnosticMessageText(diagnostic.messageText, '\n'));
}
process.exit(errors.length ? 1 : 0);
