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
const BY_ROLE_OR_LABEL =
  "A flow test finds an element as a person does, with getByRole or getByLabel. Layout, styling and test ids change with a redesign.";
const PAGE_CALLS =
  "On the page a flow test calls goto, reload, goBack, goForward, getByRole, getByLabel, route and unroute. Every other method of the page takes a selector or changes the page.";
const EXPECT_ON_A_LOCATOR =
  "A flow test asserts with expect on a locator, which waits for what a person sees. A read of the page tells one moment.";
const NO_FIXED_WAIT =
  "A flow test waits for what a person sees, with an expect on a locator. A fixed wait is too short on a slow machine.";
const REAL_APP =
  "A flow test passes only when the real app works. It answers no request in place of the core server, sends none past the browser and runs no code in the page.";
const NO_HIDDEN_FAILURE = "A flow test fails when one of its steps fails. try, catch and toPass hide the failure.";
const CONFIGURED_TIMEOUTS = "A flow test keeps the timeouts of playwright.config.ts. A person decides to raise one.";
const EVERY_RUN = "A flow test runs on every run. A person decides to remove one.";
const WHOLE_PAGE = "The accessibility check covers the whole page with every rule. Repair the cause of a violation.";
const FLOW_TEST_IMPORTS =
  "A flow test imports from its own directory, @playwright/test and @axe-core/playwright, so these rules cover all of its code.";

const snapshotAssertions = {
  selector:
    "CallExpression[callee.property.name=/^(toMatchSnapshot|toMatchInlineSnapshot|toMatchFileSnapshot|toThrowErrorMatchingSnapshot|toThrowErrorMatchingInlineSnapshot|toHaveScreenshot|toMatchScreenshot|toMatchAriaSnapshot)$/]",
  message: NO_SNAPSHOT,
};
const flowTestShortcuts = [
  {
    selector:
      "CallExpression[callee.property.name=/^(locator|frameLocator|getByTestId|getByText|getByTitle|getByAltText|getByPlaceholder|\\$|\\$\\$|\\$eval|\\$\\$eval|waitForSelector|mainFrame|frames|frame|dragAndDrop)$/]",
    message: BY_ROLE_OR_LABEL,
  },
  // A method of the page with the name of a method of a locator takes a selector first.
  {
    selector:
      "CallExpression[callee.property.name=/^(click|dblclick|tap|hover|focus|check|uncheck)$/][arguments.0.type=/^(Literal|TemplateLiteral)$/]",
    message: BY_ROLE_OR_LABEL,
  },
  {
    selector:
      "CallExpression[callee.property.name=/^(fill|type|press|pressSequentially|selectOption|setInputFiles|setChecked)$/][arguments.1][arguments.1.type!='ObjectExpression']",
    message: BY_ROLE_OR_LABEL,
  },
  // The mouse and the touchscreen act on coordinates.
  { selector: "MemberExpression[property.name=/^(mouse|touchscreen)$/]", message: BY_ROLE_OR_LABEL },
  {
    selector:
      "CallExpression[callee.object.name='page'][callee.property.name!=/^(goto|reload|goBack|goForward|getByRole|getByLabel|route|unroute)$/]",
    message: PAGE_CALLS,
  },
  {
    selector:
      "CallExpression[callee.property.name=/^(innerText|innerHTML|textContent|allTextContents|allInnerTexts|inputValue|getAttribute|content|isVisible|isHidden|isEnabled|isDisabled|isChecked|isEditable)$/]",
    message: EXPECT_ON_A_LOCATOR,
  },
  { selector: "CallExpression[callee.property.name='screenshot']", message: NO_SNAPSHOT },
  { selector: "CallExpression[callee.property.name='waitForTimeout']", message: NO_FIXED_WAIT },
  {
    selector:
      "CallExpression[callee.property.name=/^(fulfill|routeFromHAR|evaluate|evaluateHandle|evaluateAll|waitForFunction|addInitScript|setContent|addScriptTag|addStyleTag|exposeFunction|exposeBinding|dispatchEvent)$/]",
    message: REAL_APP,
  },
  // The request fixture and the request property send requests without the browser app.
  { selector: "MemberExpression[property.name='request']", message: REAL_APP },
  { selector: "ObjectPattern > Property[key.name='request']", message: REAL_APP },
  { selector: "ImportSpecifier[imported.name='request']", message: REAL_APP },
  { selector: "TryStatement", message: NO_HIDDEN_FAILURE },
  { selector: "CallExpression[callee.property.name=/^(toPass|catch)$/]", message: NO_HIDDEN_FAILURE },
  {
    selector: "MemberExpression[property.name=/^(slow|setTimeout|setDefaultTimeout|setDefaultNavigationTimeout)$/]",
    message: CONFIGURED_TIMEOUTS,
  },
  { selector: "MemberExpression[property.name=/^(skip|fixme|fail|only)$/]", message: EVERY_RUN },
  {
    selector:
      "CallExpression[callee.property.name=/^(include|exclude|disableRules|withRules|setLegacyMode|options|configure)$/]",
    message: WHOLE_PAGE,
  },
  { selector: "ImportExpression", message: FLOW_TEST_IMPORTS },
];
// Every import source but ./<name>, @playwright/test and @axe-core/playwright.
const outsideFlowTests = "^(?!\\./[\\w-]+$|@playwright/test$|@axe-core/playwright$)";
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
    // A flow test protects a journey through the app. It stays green under a
    // redesign and turns red when the journey breaks.
    files: ["flows/**"],
    rules: {
      "no-restricted-syntax": ["error", snapshotAssertions, ...flowTestShortcuts],
      "no-restricted-imports": [
        "error",
        { patterns: [{ regex: outsideFlowTests, message: FLOW_TEST_IMPORTS }] },
      ],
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
