To start using GLS, you need to configure two types of settings in
*Inventory - Configuration- Delivery* or *Inventory - Configuration -
Settings* which leads to the right section in inventory global settings.
First you have the *Carrier Account* where you find account number and
password then you also have *Shipping Methods* with other GLS parameters
to configure such as contact ID, urls and return address. These 2 types
of settings use **"GLS"** as delivery type. The contact ID corresponds
to the sender which needs to be a contact in the GLS database. This
determines the default return address, as well as the billing. You can
also configure the tracking url that is used for each carrier.

Two authentication modes are supported for the GLS ShipIT REST API:

- **User / password**: GLS ShipIT installed on your premises (or direct
  basic-auth credentials): the carrier account's account and password are
  the ShipIT REST user credentials, and the Service Url points to the
  backend (e.g. https://host:8443/backend/rs/).
- **Developer portal app (Authentication API v2)**: the centrally hosted
  GLS API on the European gateway. Create an app on the GLS developer
  portal (https://dev-portal.gls-group.net) and enable the
  *Authentication API v2* and *ShipIT-Farm API v1* products for it. Set the
  Authentication Service Url (https://api.gls-group.net/oauth2/v2 in
  production, https://api-sandbox.gls-group.net/oauth2/v2 in test mode).
  The carrier account's account and password are then the app client id
  and secret: an OAuth token is requested from the GLS Authentication
  API v2 and sent as a Bearer token on every request (tokens are cached
  for their validity, up to four hours).

In the developer portal mode, the Service Url is the base URL of your
country's API product on the gateway, e.g.
https://api.gls-group.net/glsbel-yourglsbe-api-v1 for GLS Belgium
(https://api-sandbox.gls-group.net/glsbel-yourglsbe-api-v1 in test
mode). GLS must also activate the API product for your app: send your
app ID and your GLS Contact ID (the 10 character number given with your
GLS contract, e.g. 056A165x14) to your GLS contact (for Belgium:
e-tools@gls-belgium.com). Until GLS has done this, the *Test Connection*
button reports that the backend refuses the requests.

The *Test Connection* button on the GLS configuration page checks the
whole chain: the OAuth token (developer portal mode), the API gateway,
and an authenticated read-only parcelshop search on the backend.

Note: MyGLS countries (HU, CZ, SK, SI, HR, RO, RS) use a different API
family and are not supported by this module.

For client integration tests you need to fill your credentials in the
tests/common.py.
