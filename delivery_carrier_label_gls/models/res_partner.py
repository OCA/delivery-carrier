# Copyright 2021 ACSONE SA/NV
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).

import re
from collections import defaultdict

from odoo import models
from odoo.exceptions import ValidationError

GLS_MAX_LENGTHS = defaultdict(lambda: 40)
GLS_MAX_LENGTHS.update(eMail=80, ZIPCode=10, CountryCode=2)


def keep_alphanumeric(s):
    return re.sub(r"[\W_]", "", s)


def keep_digits(s):
    return re.sub("[^0-9]", "", s)


def len_is(n):
    return lambda s: len(s) == n


country_normalize_validate = {
    "BE": (keep_digits, len_is(4)),
    "LU": (keep_digits, len_is(4)),
    "FR": (keep_digits, len_is(5)),
    "DE": (keep_digits, len_is(5)),
}
COUNTRY_NORMALIZE_VALIDATE = defaultdict(lambda: (keep_alphanumeric, lambda s: bool(s)))
COUNTRY_NORMALIZE_VALIDATE.update(country_normalize_validate)


class ResPartner(models.Model):
    _inherit = "res.partner"

    def _gls_prepare_address(self):
        self.ensure_one()
        address_payload = {}
        mapping = {
            "name": "Name1",
            "street": "Street",
            "street2": "StreetNumber",
            "city": "City",
            "email": "eMail",
            "zip": "ZIPCode",
            "phone": "FixedLinePhonenumber",
            "country_id.code": "CountryCode",
            "state_id.name": "Province",
        }
        mapping_optional = {"phone", "street2", "state_id.name"}
        for key, gls_key in mapping.items():
            if key == "country_id.code":
                value = self.country_id.code
            elif key == "state_id.name":
                value = self.state_id.name
            else:
                value = self[key]
            if not value and key not in mapping_optional:
                msg = self.env._(
                    "Missing required parameter %(key)s on partner %(partner)s",
                    key=key,
                    partner=self.name,
                )
                raise ValidationError(msg)
            if value:
                address_payload[gls_key] = value[: GLS_MAX_LENGTHS[gls_key]]
        if address_payload["CountryCode"] == "MC":  # for GLS Monaco is France
            address_payload["CountryCode"] = "FR"  # read commit for explanation
        address_payload["ZIPCode"] = self._get_iso_zip(
            validate_raises=True, country_code=address_payload["CountryCode"]
        )
        return address_payload

    def _get_iso_zip(self, validate_raises=False, country_code=None):
        """GLS does not support common ways to format the zip, and will raise.
        Typically in Luxembourg they are written L-4280 or in certain countries
        they might add some space or dash for readability.
        """
        self.ensure_one()
        country_code = country_code or self.country_id.code
        normalize, validate = COUNTRY_NORMALIZE_VALIDATE[country_code]
        iso_zip = normalize(self.zip)
        if validate_raises and not validate(iso_zip):
            msg = self.env._(
                "Not a valid ZIP code for country %(country)s: %(zip)s",
                country=country_code,
                zip=self.zip,
            )
            raise ValidationError(msg)
        return iso_zip
