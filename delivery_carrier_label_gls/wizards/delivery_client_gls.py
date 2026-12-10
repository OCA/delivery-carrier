# Copyright 2021 ACSONE SA/NV
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).
# pylint: disable=unbalanced-tuple-unpacking

import logging

import requests

from odoo import api, fields, models
from odoo.exceptions import ValidationError

_logger = logging.getLogger(__name__)

HEADERS = {  # a GLS service constant.
    "Accept": "application/glsVersion1+json, application/json",
    "Content-Type": "application/glsVersion1+json",
}


class DeliveryClientGls(models.TransientModel):
    _name = "delivery.client.gls"
    _description = "GLS API client"

    carrier_id = fields.Many2one("delivery.carrier", required=True)

    @api.constrains("carrier_id")
    def _constrain_carrier(self):
        for record in self:
            if record.carrier_id.delivery_type != "gls":
                raise ValidationError(record.env._("This is not a GLS client."))

    def _get_contact_id(self):
        self.ensure_one()
        contact_id = self.carrier_id.gls_contact_id
        if not contact_id:
            raise ValidationError(self.env._("Your GLS Contact ID is not configured."))
        return contact_id

    def _get_gls_connections_parameters(self):
        self.ensure_one()
        test_mode = not self.carrier_id.prod_environment
        url_key = "gls_url_test" if test_mode else "gls_url"
        if not self.carrier_id[url_key]:
            raise ValidationError(
                self.env._(
                    "The %(url_key)s is missing in the delivery configuration.",
                    url_key=url_key,
                )
            )
        return (
            self.carrier_id[url_key],
            self.carrier_id.carrier_account_id.account,
            self.carrier_id.carrier_account_id.password,
        )

    def get_end_of_day_report(self, date=False):
        date = date or fields.Date.today()
        params = {"date": fields.Date.to_string(date)}
        return self._post("shipments/endofday", params=params)

    def validate_parcel(self, payload):
        payload["Shipment"]["Product"] = "PARCEL"
        payload["Shipment"]["Shipper"] = {"ContactID": self._get_contact_id()}
        return self._post("shipments/validate", json=payload)

    def create_parcel(self, payload):
        payload["Shipment"]["Shipper"] = {"ContactID": self._get_contact_id()}
        if self.carrier_id.gls_return_partner_id:
            address = self.carrier_id.gls_return_partner_id._gls_prepare_address()
            payload["Shipment"]["Shipper"]["AlternativeShipperAddress"] = address
        payload["PrintingOptions"] = {
            "ReturnLabels": {
                "TemplateSet": self.carrier_id.gls_label_template or "NONE",
                "LabelFormat": self.carrier_id.gls_label_format.upper(),
            }
        }
        try:
            response = self._post("shipments", json=payload)
        except ValidationError as e:
            if "ARTICLES_VALID_FOR_COUNTRY" in e.args[0]:
                payload["Shipment"].pop(
                    "Service"
                )  # let GLS use default available service
                response = self._post("shipments", json=payload)
            else:
                raise
        return response

    def cancel_parcel(self, parcel_tracking):
        end_url = f"shipments/cancel/{parcel_tracking}"
        response = self._post(end_url)
        if response["result"] not in ["CANCELLED", "CANCELLATION_PENDING"]:
            raise ValidationError(
                self.env._("This package cannot be cancelled anymore.")
            )
        return response

    def getAllowedServices(self, payload):
        return self._post("shipments/allowedservices", json=payload)

    def getParcelShopsByCountryCode(self, country_code):
        return self._get(f"parcelshop/country/{country_code}")

    def _get(self, url_endpoint, **kwargs):
        return self._request(requests.get, url_endpoint, **kwargs)

    def _post(self, url_endpoint, **kwargs):
        return self._request(requests.post, url_endpoint, **kwargs)

    def _request(self, verb, url_endpoint, **kwargs):
        root_url, login, password = self._get_gls_connections_parameters()
        url = root_url + url_endpoint if url_endpoint else root_url
        _logger.info("GLS request: %s", kwargs)
        response = verb(url, auth=(login, password), headers=HEADERS, **kwargs)
        log = (response.status_code, response.headers, response.content)
        _logger.info("GLS response:\ncode: %s\nheaders: %s\ncontent: %s", *log)
        if not response.ok:
            error = self.env._("GLS: cannot perform this operation. Original error: %s")
            msg = response.headers.get("message") or response.text
            message = " ".join(
                (str(response.status_code), msg or self.env._("Unknown error."))
            )
            raise ValidationError(error % message)
        return response.json()
