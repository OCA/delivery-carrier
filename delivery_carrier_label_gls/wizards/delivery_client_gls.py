# Copyright 2021 ACSONE SA/NV
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).
# pylint: disable=unbalanced-tuple-unpacking

import logging
from datetime import timedelta

import requests

from odoo import api, fields, models
from odoo.exceptions import ValidationError

_logger = logging.getLogger(__name__)

HEADERS = {  # a GLS service constant.
    "Accept": "application/glsVersion1+json, application/json",
    "Content-Type": "application/glsVersion1+json",
}

# renew the token before it actually expires
TOKEN_EXPIRY_MARGIN = timedelta(minutes=1)
REQUEST_TIMEOUT = 30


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

    def _get_bearer_token(self):
        """Fetch an OAuth token from the GLS Authentication API v2.

        The GLS ShipIT Farm requires an OAuth 2.0 token (RFC 6749
        client_credentials grant) on every request. Tokens are valid for
        up to four hours and each token request counts towards the app
        daily quota, so the token is cached on the carrier until shortly
        before its expiration.
        """
        self.ensure_one()
        carrier = self.carrier_id
        now = fields.Datetime.now()
        if carrier.gls_access_token and carrier.gls_token_expiration > (
            now + TOKEN_EXPIRY_MARGIN
        ):
            return carrier.gls_access_token
        test_mode = not carrier.prod_environment
        url_key = "gls_auth_url_test" if test_mode else "gls_auth_url"
        auth_url = (carrier[url_key] or "").rstrip("/")
        if not auth_url:
            raise ValidationError(
                self.env._(
                    "The %(url_key)s is missing in the delivery configuration.",
                    url_key=url_key,
                )
            )
        if not auth_url.endswith("/token"):
            auth_url += "/token"
        client_id = carrier.carrier_account_id.account
        client_secret = carrier.carrier_account_id.password
        _logger.info("GLS Authentication API v2: requesting access token")
        response = requests.post(
            auth_url,
            auth=(client_id, client_secret),
            data={"grant_type": "client_credentials"},
            timeout=REQUEST_TIMEOUT,
        )
        _logger.info(
            "GLS Authentication API v2 response: code: %s content: %s",
            response.status_code,
            response.content,
        )
        if not response.ok:
            error = self.env._("GLS: cannot get an access token. Original error: %s")
            fault = response.json().get("errors") if response.content else None
            message = fault[0]["message"] if fault else response.text
            raise ValidationError(error % message)
        token_data = response.json()
        carrier.gls_access_token = token_data["access_token"]
        expires_in = timedelta(seconds=token_data.get("expires_in", 4 * 3600))
        carrier.gls_token_expiration = now + expires_in
        return carrier.gls_access_token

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

    def test_connection(self):
        """Test the whole connection chain and report the failing step.

        In basic mode (locally installed GLS ShipIT), a single
        authenticated read-only parcelshop search is used as ping.

        In oauth2 mode (developer-portal API product), the gateway
        health check is tried first (it validates the OAuth token),
        then the parcelshop search: the API backend only serves it once
        GLS has activated the API product for the app and its GLS
        Contact ID.
        """
        self.ensure_one()
        if self.carrier_id.gls_auth_mode == "oauth2":
            self._test_connection_health()
        return self._test_connection_ping()

    def _test_connection_health(self):
        """Check the health endpoint exposed by the API product.

        A 404 means the product does not expose the health check: the
        parcelshop ping alone then decides the outcome.
        """
        response = requests.get(
            self._get_health_url(),
            headers={"Authorization": f"Bearer {self._get_bearer_token()}"},
            timeout=REQUEST_TIMEOUT,
        )
        _logger.info(
            "GLS health check response: code: %s content: %s",
            response.status_code,
            response.content,
        )
        if response.ok:
            return response.json() if response.content else True
        if response.status_code == 404:
            _logger.info(
                "GLS health check not available (404); continuing with an "
                "authenticated parcelshop search."
            )
            return False
        error = self.env._("GLS: connection test failed. Original error: %s")
        msg = response.headers.get("message") or response.text
        message = " ".join(
            (str(response.status_code), msg or self.env._("Unknown error."))
        )
        raise ValidationError(error % message)

    def _test_connection_ping(self):
        country_code = (
            self.carrier_id.gls_return_partner_id.country_id.code
            or self.carrier_id.company_id.country_id.code
            or "BE"
        )
        try:
            return self.getParcelShopsByCountryCode(country_code)
        except ValidationError as error:
            if self.carrier_id.gls_auth_mode != "oauth2":
                raise
            raise ValidationError(
                self.env._(
                    "GLS accepted the credentials, but the API backend "
                    "refused the request: %(error)s. "
                    "Ask your GLS contact to activate your developer portal app "
                    "(app id and GLS Contact ID) for your country's API product.",
                    error=str(error),
                )
            ) from error

    def _get_health_url(self):
        """Build the developer-portal health check URL."""
        self.ensure_one()
        test_mode = not self.carrier_id.prod_environment
        url_key = "gls_url_test" if test_mode else "gls_url"
        service_url = (self.carrier_id[url_key] or "").rstrip("/")
        if not service_url:
            raise ValidationError(
                self.env._(
                    "The %(url_key)s is missing in the delivery configuration.",
                    url_key=url_key,
                )
            )
        return f"{service_url}/v1/health/authenticated"

    def _get(self, url_endpoint, **kwargs):
        return self._request(requests.get, url_endpoint, **kwargs)

    def _post(self, url_endpoint, **kwargs):
        return self._request(requests.post, url_endpoint, **kwargs)

    def _request(self, verb, url_endpoint, **kwargs):
        root_url, login, password = self._get_gls_connections_parameters()
        if url_endpoint:
            # tolerate service URLs with or without a trailing slash
            url = f"{root_url.rstrip('/')}/{url_endpoint.lstrip('/')}"
        else:
            url = root_url
        headers = dict(HEADERS)
        auth = (login, password)
        oauth2 = self.carrier_id.gls_auth_mode == "oauth2"
        if oauth2:
            headers["Authorization"] = f"Bearer {self._get_bearer_token()}"
            auth = None
        kwargs.setdefault("timeout", REQUEST_TIMEOUT)
        _logger.info("GLS request: %s", kwargs)
        response = verb(url, auth=auth, headers=headers, **kwargs)
        if oauth2 and response.status_code == 401:
            # the token may have been revoked server side: drop the cached
            # token, get a fresh one and retry once
            self.carrier_id.gls_access_token = False
            headers["Authorization"] = f"Bearer {self._get_bearer_token()}"
            response = verb(url, auth=auth, headers=headers, **kwargs)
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
