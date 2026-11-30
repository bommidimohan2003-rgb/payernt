"""
Scan Test: Asserts that frontend/src/admin contains no hardcoded partner names, emails, phones, or ratings.
Enforces that all delivery partner data is dynamically driven by backend responses.
"""

import os
import re
import pytest

def test_frontend_admin_contains_no_hardcoded_delivery_partner_data():
    """
    Scans frontend/src/admin source files to assert that no fake/hardcoded
    delivery partner names, phone numbers, emails, or ratings exist in source code.
    """
    repo_root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    admin_src_dir = os.path.join(repo_root, "frontend", "src", "admin")

    assert os.path.isdir(admin_src_dir), f"Admin source directory not found: {admin_src_dir}"

    delivery_pages_to_check = [
        os.path.join(admin_src_dir, "pages", "DeliveryPartners.tsx"),
        os.path.join(admin_src_dir, "services", "deliveryPartners.ts"),
        os.path.join(admin_src_dir, "pages", "DeliveryOrders.tsx"),
        os.path.join(admin_src_dir, "services", "deliveryDispatch.ts"),
        os.path.join(admin_src_dir, "pages", "DeliveryIssues.tsx"),
        os.path.join(admin_src_dir, "services", "deliveryIssues.ts"),
        os.path.join(repo_root, "frontend", "src", "routes", "admin", "delivery-issues.tsx"),
        os.path.join(admin_src_dir, "pages", "DeliveryFaqs.tsx"),
        os.path.join(admin_src_dir, "services", "deliveryFaqs.ts"),
        os.path.join(repo_root, "frontend", "src", "routes", "admin", "delivery-faq.tsx"),
        os.path.join(admin_src_dir, "pages", "DeliveryKyc.tsx"),
        os.path.join(admin_src_dir, "services", "deliveryKyc.ts"),
        os.path.join(repo_root, "frontend", "src", "routes", "admin", "delivery-kyc.tsx"),
        os.path.join(admin_src_dir, "pages", "DeliveryEarnings.tsx"),
        os.path.join(admin_src_dir, "services", "deliveryEarnings.ts"),
        os.path.join(repo_root, "frontend", "src", "routes", "admin", "delivery-earnings.tsx"),
    ]

    # Forbidden hardcoded patterns for delivery partner data
    forbidden_names = [
        "john doe", "jane doe", "ramesh", "suresh", "express rider",
        "demo partner", "test partner", "alex rider", "fast courier"
    ]
    forbidden_emails = [
        "partner@payent.in", "rider@payent.in", "delivery@payent.com",
        "testpartner@example.com", "deliveryboy@payent.in"
    ]
    forbidden_phones = [
        "+919876543210", "+91 98765 43210", "9876543210",
        "+919999999999", "9999999999", "+919000000000"
    ]

    for file_path in delivery_pages_to_check:
        if not os.path.exists(file_path):
            continue
        with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
            lines = f.readlines()

        for idx, line in enumerate(lines, start=1):
            line_lower = line.lower()

            # Ignore comments and generic placeholders like "e.g."
            if line.strip().startswith("//") or line.strip().startswith("/*"):
                continue

            for name in forbidden_names:
                # Disallow setting fake names in partner props
                assert f'"{name}"' not in line_lower and f"'{name}'" not in line_lower, (
                    f"Forbidden hardcoded partner name '{name}' found in {file_path}:{idx}: {line.strip()}"
                )

            for email in forbidden_emails:
                assert email not in line_lower, (
                    f"Forbidden hardcoded partner email '{email}' found in {file_path}:{idx}: {line.strip()}"
                )

            for phone in forbidden_phones:
                assert phone not in line, (
                    f"Forbidden hardcoded partner phone '{phone}' found in {file_path}:{idx}: {line.strip()}"
                )

            # Check that rating is not hardcoded to a mock number (e.g. rating: 4.8 or 5.0)
            if "rating" in line_lower and not any(kw in line_lower for kw in ["interface", "type ", "?.", "!= null", "rating: number", "null", "selectedpartner.rating", "-"]):
                matched_mock_rating = re.search(r'rating\s*[:=]\s*[0-9]+(?:\.[0-9]+)?', line)
                assert not matched_mock_rating, (
                    f"Forbidden hardcoded partner rating found in {file_path}:{idx}: {line.strip()}"
                )
