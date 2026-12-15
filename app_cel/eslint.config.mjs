// Solo una regla: los hooks de React siempre en el mismo orden (nunca después de un «return»). Romperla deja la app en
// negro en cuanto cambia un dato (pasó con el buzón). La corre tests/test_reglas_hooks.py.
import hooks from "eslint-plugin-react-hooks";
export default [{
  files: ["src/**/*.jsx", "src/**/*.js"],
  languageOptions: { ecmaVersion: 2024, sourceType: "module", parserOptions: { ecmaFeatures: { jsx: true } } },
  plugins: { "react-hooks": hooks },
  rules: { "react-hooks/rules-of-hooks": "error" },
}];
