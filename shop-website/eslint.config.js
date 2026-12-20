import js from '@eslint/js';
import globals from 'globals';
import tseslint from 'typescript-eslint';
import html from '@html-eslint/eslint-plugin';

const htmlRules = [
  'require-lang',
  'require-img-alt',
  'require-doctype',
  'require-title',
  'no-multiple-h1',
  'no-duplicate-id',
  'require-li-container',
  'no-obsolete-tags',
  'no-obsolete-attrs',
  'require-closing-tags',
  'no-duplicate-attrs',
  'no-duplicate-in-head',
].reduce((acc, name) => {
  acc[`@html-eslint/${name}`] = 'error';
  return acc;
}, {});

export default [
  { ignores: ['dist/**', 'node_modules/**'] },
  js.configs.recommended,
  ...tseslint.configs.recommended,
  {
    files: ['**/*.js', '**/*.ts'],
    languageOptions: {
      globals: { ...globals.browser, ...globals.node },
    },
  },
  {
    files: ['**/*.html'],
    plugins: html.configs['flat/recommended'].plugins,
    languageOptions: html.configs['flat/recommended'].languageOptions,
    rules: htmlRules,
  },
];
