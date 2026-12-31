import next from "eslint-config-next/core-web-vitals";
import ts from "eslint-config-next/typescript";

// React calls what an effect returns as its cleanup. In `useEffect(() => el.scrollIntoView())` that is
// a promise in current Chrome, which crashes the page when the reader moves on.
const effects = {
  rules: {
    "no-restricted-syntax": [
      "error",
      {
        selector:
          "CallExpression[callee.name=/^use(Layout)?Effect$/] > ArrowFunctionExpression[body.type!='BlockStatement'][body.type!='ArrowFunctionExpression']",
        message: "Put the effect in braces, so that it returns nothing or a cleanup function.",
      },
    ],
  },
};

const config = [...next, ...ts, effects, { ignores: [".next/**", "next-env.d.ts", "lib/schema.d.ts"] }];
export default config;
