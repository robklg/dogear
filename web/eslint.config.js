// Guardrails of the browser app. Each rule states its reason in its message.
import tseslint from "typescript-eslint";

const NO_REACT =
  "The app uses Preact without the React compatibility layer. Import from preact or @preact/signals.";
const NO_SNAPSHOT =
  "Snapshot and screenshot assertions break on every redesign. Assert on a role, a label or a value.";
const NO_HARD_CODED_TEXT =
  "User-facing text lives in the message catalogs under src/messages, one per locale.";
const NO_BROWSER_IN_LOGIC =
  "Logic runs without a browser. Pass the value in from a component or from main.tsx.";

const snapshotAssertions = {
  selector:
    "CallExpression[callee.property.name=/^(toMatchSnapshot|toMatchInlineSnapshot|toMatchFileSnapshot|toThrowErrorMatchingSnapshot|toThrowErrorMatchingInlineSnapshot|toHaveScreenshot|toMatchScreenshot)$/]",
  message: NO_SNAPSHOT,
};
const hardCodedText = [
  { selector: "JSXText[value=/\\S/]", message: NO_HARD_CODED_TEXT },
  { selector: "JSXElement > JSXExpressionContainer > Literal[value=/\\S/]", message: NO_HARD_CODED_TEXT },
  { selector: "JSXElement > JSXExpressionContainer > TemplateLiteral", message: NO_HARD_CODED_TEXT },
  {
    selector: "JSXAttribute[name.name=/^(alt|aria-label|placeholder|title)$/] > Literal",
    message: NO_HARD_CODED_TEXT,
  },
];

export default tseslint.config(
  { ignores: ["dist", "public", "src/api/generated", "eslint.config.js", ".dependency-cruiser.cjs"] },
  ...tseslint.configs.strictTypeChecked,
  ...tseslint.configs.stylisticTypeChecked,
  {
    languageOptions: {
      parserOptions: { projectService: true, tsconfigRootDir: import.meta.dirname },
    },
    linterOptions: { reportUnusedDisableDirectives: "error" },
    rules: {
      "no-restricted-imports": [
        "error",
        {
          paths: ["react", "react-dom", "preact/compat"].map((name) => ({ name, message: NO_REACT })),
          patterns: [{ group: ["react/*", "react-dom/*", "preact/compat/*"], message: NO_REACT }],
        },
      ],
      "no-restricted-syntax": ["error", snapshotAssertions],
      "@typescript-eslint/explicit-module-boundary-types": "error",
      "@typescript-eslint/switch-exhaustiveness-check": "error",
    },
  },
  {
    // Components render; they hold no logic. The limit pushes decisions into src/logic.
    files: ["src/components/**/*.tsx"],
    ignores: ["**/*.test.tsx"],
    rules: {
      complexity: ["error", 4],
      "no-restricted-syntax": ["error", snapshotAssertions, ...hardCodedText],
    },
  },
  {
    files: ["src/logic/**"],
    rules: {
      "no-restricted-globals": [
        "error",
        ...["document", "window", "navigator", "location", "fetch", "localStorage", "sessionStorage"].map(
          (name) => ({ name, message: NO_BROWSER_IN_LOGIC }),
        ),
      ],
    },
  },
);
