/**
 * Standalone verification script for paise parsing logic.
 * NOTE: This is a standalone copy of parseRupeesToPaise from frontend/src/admin/services/deliveryEarnings.ts
 * clearly labeled as a copy because frontend/package.json currently lacks a test runner (Vitest/Jest).
 * A real test runner (e.g. `npm install -D vitest`) is recommended for running deliveryEarnings.test.ts.
 */

function parseRupeesToPaiseCopy(input, maxPaise = 100_000_000) {
  if (typeof input !== "string") {
    throw new Error("Input must be a string");
  }
  const trimmed = input.trim();
  if (!trimmed) {
    throw new Error("Amount is required");
  }

  // Regex strictly matching non-negative integers or decimals with 1 or 2 decimal digits
  const match = trimmed.match(/^(\d+)(?:\.(\d{1,2}))?$/);
  if (!match) {
    throw new Error("Invalid rupee amount format. Enter a positive number with up to 2 decimal places (e.g. 50 or 50.50).");
  }

  const wholeStr = match[1];
  const fracStr = match[2] || "";

  // Parse whole part safely as integer
  const whole = parseInt(wholeStr, 10);
  if (Number.isNaN(whole)) {
    throw new Error("Invalid number");
  }

  // Normalize fractional part to exactly 2 digits (e.g. .5 -> 50, .05 -> 5)
  let frac = 0;
  if (fracStr.length === 1) {
    frac = parseInt(fracStr, 10) * 10;
  } else if (fracStr.length === 2) {
    frac = parseInt(fracStr, 10);
  }

  // Integer arithmetic: whole * 100 + frac (avoids floating-point imprecision)
  const totalPaise = whole * 100 + frac;

  if (totalPaise <= 0) {
    throw new Error("Amount must be greater than zero");
  }

  if (totalPaise > maxPaise) {
    throw new Error(`Amount cannot exceed ₹${(maxPaise / 100).toLocaleString("en-IN")}`);
  }

  return totalPaise;
}

// Verification assertions
const cases = [
  { input: "50", expected: 5000 },
  { input: "50.5", expected: 5050 },
  { input: "50.50", expected: 5050 },
  { input: "0.25", expected: 25 },
  { input: "123.45", expected: 12345 },
  { input: " 100.00 ", expected: 10000 },
  { input: "1000000", max: 100_000_000, expected: 100000000 },
];

let passed = 0;
for (const tc of cases) {
  const result = parseRupeesToPaiseCopy(tc.input, tc.max);
  if (result !== tc.expected) {
    console.error(`FAIL: parseRupeesToPaise("${tc.input}") = ${result}, expected ${tc.expected}`);
    process.exit(1);
  }
  passed++;
}

// Rejection test cases
const invalidCases = ["", "abc", "-50", "50.123", "50.", ".50", "0", "0.00"];
for (const inv of invalidCases) {
  try {
    parseRupeesToPaiseCopy(inv);
    console.error(`FAIL: expected error for invalid input: "${inv}"`);
    process.exit(1);
  } catch (e) {
    passed++;
  }
}

console.log(`[PASS] Standalone check-paise.mjs: all ${passed} tests passed successfully.`);
