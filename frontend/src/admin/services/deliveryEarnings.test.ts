// @ts-nocheck
/**
 * Unit tests for Delivery Earnings helpers:
 * - parseRupeesToPaise
 * - formatPaiseAsINR
 *
 * Can be executed with Vitest or Jest once added to frontend/package.json.
 */

import { parseRupeesToPaise, formatPaiseAsINR } from "./deliveryEarnings";

describe("deliveryEarnings helpers", () => {
  describe("formatPaiseAsINR", () => {
    it("formats integer paise into INR currency representation", () => {
      expect(formatPaiseAsINR(5000)).toBe("₹50.00");
      expect(formatPaiseAsINR(5050)).toBe("₹50.50");
      expect(formatPaiseAsINR(25)).toBe("₹0.25");
      expect(formatPaiseAsINR(0)).toBe("₹0.00");
      expect(formatPaiseAsINR(100000)).toBe("₹1,000.00");
    });
  });

  describe("parseRupeesToPaise", () => {
    it("parses whole rupee strings into integer paise without float math", () => {
      expect(parseRupeesToPaise("50")).toBe(5000);
      expect(parseRupeesToPaise("1")).toBe(100);
      expect(parseRupeesToPaise("1000")).toBe(100000);
    });

    it("parses single decimal rupee strings correctly", () => {
      expect(parseRupeesToPaise("50.5")).toBe(5050);
      expect(parseRupeesToPaise("0.5")).toBe(50);
    });

    it("parses two decimal rupee strings precisely without float precision loss", () => {
      expect(parseRupeesToPaise("49.99")).toBe(4999);
      expect(parseRupeesToPaise("50.50")).toBe(5050);
      expect(parseRupeesToPaise("0.25")).toBe(25);
    });

    it("rejects numbers with more than 2 decimal places", () => {
      expect(parseRupeesToPaise("50.123")).toBeNull();
      expect(parseRupeesToPaise("0.999")).toBeNull();
    });

    it("rejects non-positive, negative, and invalid formats", () => {
      expect(parseRupeesToPaise("-50")).toBeNull();
      expect(parseRupeesToPaise("0")).toBeNull();
      expect(parseRupeesToPaise("0.00")).toBeNull();
      expect(parseRupeesToPaise("")).toBeNull();
      expect(parseRupeesToPaise("abc")).toBeNull();
      expect(parseRupeesToPaise("50.0.0")).toBeNull();
    });

    it("enforces maxPaise upper bound when supplied", () => {
      expect(parseRupeesToPaise("1000.00", 100000)).toBe(100000);
      expect(parseRupeesToPaise("1000.01", 100000)).toBeNull();
    });
  });
});
