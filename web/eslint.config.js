// Guardrails of the browser app. Each rule states its reason in its message.
import tseslint from "typescript-eslint";

const NO_REACT =
  "The app uses Preact without the React compatibility layer. Import from preact or @preact/signals.";
const NO_SNAPSHOT =
  "Snapshot and screenshot assertions break on every redesign. Assert on a role, a label or a value.";
const NO_HARD_CODED_TEXT =
  "User-facing text lives in the message catalogs under src/messages, one per locale.";
const NO_TEXT_IN_A_COMPONENT =
  "A component holds no text for a person. Add a key to the message catalogs under src/messages and render it. A string in a component is one word of letters, digits, hyphens and underscores, such as an id.";
const NO_BROWSER_IN_LOGIC =
  "Logic runs without a browser. Pass the value in from a component or from main.tsx.";
const SCREEN_TEST_BY_ROLE_OR_LABEL =
  "A screen test finds an element as a person does, by its role and its label: getByRole, findByRole, getByLabelText. A text changes with its translation.";
const BY_ROLE_OR_LABEL =
  "A flow test finds an element as a person does, with getByRole or getByLabel. Layout, styling and test ids change with a redesign.";
const PAGE_CALLS =
  "On the page a flow test calls goto, reload, goBack, goForward, getByRole, getByLabel, route and unroute. Every other method of the page takes a selector or changes the page.";
const OWN_TEST =
  "A flow test takes test from ./app. Its page fails the test when the app met a fault, which the test of @playwright/test does not.";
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

const ONLY_NAMED_MODULES_CATCH =
  "Only src/api/index.ts, src/logic/stored.ts and src/mock/household.ts catch: there the network and the storage enter the app. Elsewhere return the outcome as a value, or let the error reach the fault boundary of src/start.tsx.";
const A_CATCH_REPORTS =
  "A catch names what it caught. It turns the one error it expects into an outcome and throws the rest, or it reports a fault with reportFault.";

// A catch, in each of its forms.
const catches = [
  { selector: "CatchClause", message: ONLY_NAMED_MODULES_CATCH },
  { selector: "CallExpression[callee.property.name='catch']", message: ONLY_NAMED_MODULES_CATCH },
  {
    selector: "CallExpression[callee.property.name='then'][arguments.length>1]",
    message: ONLY_NAMED_MODULES_CATCH,
  },
];
// A catch that hides what it caught.
const silentCatches = [
  { selector: "CatchClause[param=null]", message: A_CATCH_REPORTS },
  {
    selector: "CatchClause:not(:has(ThrowStatement, CallExpression[callee.name='reportFault']))",
    message: A_CATCH_REPORTS,
  },
];
const snapshotAssertions = {
  selector:
    "CallExpression[callee.property.name=/^(toMatchSnapshot|toMatchInlineSnapshot|toMatchFileSnapshot|toThrowErrorMatchingSnapshot|toThrowErrorMatchingInlineSnapshot|toHaveScreenshot|toMatchScreenshot|toMatchAriaSnapshot)$/]",
  message: NO_SNAPSHOT,
};
const PAGE_METHODS = "goto|reload|goBack|goForward|getByRole|getByLabel|route|unroute";
/** The calls on the page that a flow test does not make, apart from the methods named here. */
const pageCalls = (methods) => ({
  selector: `CallExpression[callee.object.name='page'][callee.property.name!=/^(${methods})$/]`,
  message: PAGE_CALLS,
});
const testOfPlaywright = {
  selector: "ImportDeclaration[source.value='@playwright/test'] > ImportSpecifier[imported.name='test']",
  message: OWN_TEST,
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
// The attributes whose value a person reads or hears.
const textAttributeName =
  "/^(alt|aria-description|aria-label|aria-placeholder|aria-roledescription|aria-valuetext|label|placeholder|title)$/";
const textAttribute = `JSXAttribute[name.name=${textAttributeName}]`;
// Every other attribute of an element holds what the browser reads, such as
// a class or an id, and so does the class that a component passes on.
const browserAttribute = `:matches(JSXOpeningElement[name.name=/^[a-z]/] > JSXAttribute[name.name!=${textAttributeName}], JSXAttribute[name.name='class'])`;
// A string that is more than one word: it holds a space or punctuation.
const text = "[value=/[^A-Za-z0-9_-]/]";
const textInTemplate = "TemplateElement[value.raw=/[^A-Za-z0-9_-]/]";
// An import names a module and a type is not rendered. The message of a
// thrown error is for a developer. A string that a value is compared with,
// such as the space key, is read and not shown.
const notRenderedIn = [
  "ImportDeclaration >",
  "ImportExpression >",
  "ExportNamedDeclaration >",
  "ExportAllDeclaration >",
  "TSLiteralType >",
  "ThrowStatement",
  "BinaryExpression[operator=/^[!=]==?$/] >",
  "SwitchCase >",
];
const notRendered = (node) => notRenderedIn.map((place) => `:not(${place} ${node})`).join("");
const rendered = (node, string) => `${string}${notRendered(node)}`;
const hardCodedText = [
  { selector: "JSXText[value=/\\S/]", message: NO_HARD_CODED_TEXT },
  { selector: "JSXElement > JSXExpressionContainer > Literal[value=/\\S/]", message: NO_HARD_CODED_TEXT },
  { selector: "JSXElement > JSXExpressionContainer > TemplateLiteral", message: NO_HARD_CODED_TEXT },
  // An empty text is the text of a decorative image.
  { selector: `${textAttribute} > Literal[value=/\\S/]`, message: NO_HARD_CODED_TEXT },
  {
    selector: `${textAttribute} > JSXExpressionContainer > :matches(Literal[value=/\\S/], TemplateLiteral)`,
    message: NO_HARD_CODED_TEXT,
  },
  // A constant, an argument or a property with text reaches the screen by
  // another road, and so does the text that a handler of an element passes on.
  {
    selector: `${rendered("Literal", `Literal${text}`)}:not(${browserAttribute} Literal)`,
    message: NO_TEXT_IN_A_COMPONENT,
  },
  {
    selector: `${rendered("TemplateElement", textInTemplate)}:not(${browserAttribute} TemplateElement)`,
    message: NO_TEXT_IN_A_COMPONENT,
  },
  {
    selector: `${browserAttribute} :function :matches(${rendered("Literal", `Literal${text}`)}, ${rendered("TemplateElement", textInTemplate)})`,
    message: NO_TEXT_IN_A_COMPONENT,
  },
];
// The queries of Testing Library that find an element by its text.
const textLocators = {
  selector:
    ":matches(MemberExpression > Identifier.property, ObjectPattern > Property > Identifier.key, ImportSpecifier > Identifier.imported)[name=/^(find|get|query)(All)?ByText$/]",
  message: SCREEN_TEST_BY_ROLE_OR_LABEL,
};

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
      "no-restricted-syntax": ["error", snapshotAssertions, ...catches],
      // A fault reaches the fault boundary of src/start.tsx, which records it once.
      "no-console": "error",
      "no-empty": "error",
      "no-useless-catch": "error",
      "no-unsafe-finally": "error",
      "preserve-caught-error": "error",
      "@typescript-eslint/explicit-module-boundary-types": "error",
      "@typescript-eslint/switch-exhaustiveness-check": "error",
      // The compiler compares the parameters of a property with those of the
      // function assigned to it. It lets a method take a narrower parameter.
      "@typescript-eslint/method-signature-style": ["error", "property"],
    },
  },
  {
    // A function that returns a promise and is not async can also throw at
    // the call, past the handling of a rejected promise.
    files: ["src/**/*.{ts,tsx}"],
    rules: { "@typescript-eslint/promise-function-async": "error" },
  },
  {
    // The modules where the network and the storage enter the app, and the
    // storage of the mock API.
    files: ["src/api/index.ts", "src/logic/stored.ts", "src/mock/household.ts"],
    rules: { "no-restricted-syntax": ["error", snapshotAssertions, ...silentCatches] },
  },
  {
    // Where a person who maintains the app finds the record of a fault.
    files: ["src/main.tsx"],
    rules: { "no-console": ["error", { allow: ["error"] }] },
  },
  {
    // Components render; they hold no logic. The limit pushes decisions into src/logic.
    files: ["src/components/**/*.{ts,tsx}"],
    ignores: ["**/*.test.{ts,tsx}"],
    rules: {
      complexity: ["error", 4],
      "no-restricted-syntax": ["error", snapshotAssertions, ...catches, ...hardCodedText],
    },
  },
  {
    // A screen test stays green under a new translation and a redesign.
    files: ["src/**/*.test.tsx", "src/test/**"],
    rules: { "no-restricted-syntax": ["error", snapshotAssertions, ...catches, textLocators] },
  },
  {
    // A flow test protects a journey through the app. It stays green under a
    // redesign and turns red when the journey breaks.
    files: ["flows/**"],
    rules: {
      "no-restricted-syntax": [
        "error",
        snapshotAssertions,
        ...flowTestShortcuts,
        pageCalls(PAGE_METHODS),
        testOfPlaywright,
      ],
      "no-restricted-imports": [
        "error",
        { patterns: [{ regex: outsideFlowTests, message: FLOW_TEST_IMPORTS }] },
      ],
    },
  },
  {
    // The one place that builds the test of the flow tests: it listens to the page for faults.
    files: ["flows/app.ts"],
    rules: {
      "no-restricted-syntax": [
        "error",
        snapshotAssertions,
        ...flowTestShortcuts,
        pageCalls(`${PAGE_METHODS}|on`),
      ],
    },
  },
  {
    files: ["src/logic/**"],
    rules: {
      "no-restricted-globals": [
        "error",
        // The global object holds each of the others as a property.
        ...[
          "document",
          "window",
          "globalThis",
          "self",
          "navigator",
          "location",
          "fetch",
          "localStorage",
          "sessionStorage",
        ].map((name) => ({ name, message: NO_BROWSER_IN_LOGIC })),
      ],
    },
  },
);
