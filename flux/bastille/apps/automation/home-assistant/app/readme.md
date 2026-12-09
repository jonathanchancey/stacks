# readme

yeah man it's late
```
http:
  use_x_forwarded_for: true
  trusted_proxies:
    - 10.131.128.0/18   # native L2 range from your Helm values
    - 10.12.0.0/25      # BGP load-balancer pool
    - 10.244.0.0/16     # pod CIDR
```

## enable native mcp for assist

home assistant stores the mcp integration and entity exposure under `/config`.
set them in the home assistant ui. clients use the existing internal https route
in [the helm release](helmrelease.yaml).

1. in **settings > voice assistants**, turn off **expose new entities** on the
   assist card. review the existing list of exposed entities. start with a
   non-sensitive sensor. keep locks, garage doors, alarms, cameras, and scripts
   unexposed. [home assistant entity exposure](https://www.home-assistant.io/voice_control/voice_remote_expose_devices/)
2. open **settings > system > ai** and enable **model context protocol**. next to
   **main url**, select **configure**. turn off **expose all ai tools**, select
   **device control**, and keep **require an administrator account** on. turn on
   **read-only** for the main url.
3. append `/api/mcp/assist` to the internal url in **settings > system > network**.
   add it as a streamable http endpoint in an mcp client that can reach the
   internal route. sign in with home assistant oauth as a dedicated non-admin
   user. [home assistant mcp client setup](https://www.home-assistant.io/integrations/mcp_server/#client-configuration)
4. list the tools in the client and check that only device control tools appear.
   read `homeassistant://assist/context-snapshot` and check that it shows the test
   sensor and omits an unexposed sensor.

every mcp client using `/api/mcp/assist` shares assist's exposure list, including
entities you keep exposed for voice control. the endpoint can control eligible
exposed entities. the **read-only** setting covers the main url and legacy sse.
[home assistant mcp options](https://www.home-assistant.io/integrations/mcp_server/#configuration-options)

to remove access for one client, revoke its refresh token in **user profile >
security**. to remove the server, delete the **model context protocol**
integration in **settings > devices & services** and restart home assistant.
[home assistant authentication](https://www.home-assistant.io/docs/authentication/)
