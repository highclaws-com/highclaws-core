import { signInByHand } from "./browser.ts"
import { credential } from "./credentials.ts"

console.log(
  `Sign in to Google as ${credential("test_browser.google_account")}` +
  ` and to GitHub as ${credential("test_browser.github_account")}, then close the window.`
)
await signInByHand("https://accounts.google.com", "https://github.com/login")
