# LiteLLM Proxy Server

To efficiently route LLM requests to their respective backends while maintaining
a simple OpenAI API endpoint that the app calls, a separately hosted LiteLLM
proxy server is used. The [`docker-compose.yml`](./docker-compose.yml) file in
this directory serves as a configuration example adapted from LiteLLM's [quick
start guide](https://docs.litellm.ai/docs/proxy/docker_quick_start).

## Server Configuration

While the compose file in this directory can be used as-is, you will need to
configure the environment variables. The [`.env.example`](./.env.example) file
provides an example, but you need to bring your own API keys of course. The
LiteLLM credentials should be a random string of any length, which can be
generated for example using the following command (on Unix systems):

```sh
openssl rand -hex 32
```

In the end, your environment variables should be in a file called `.env` so that
docker picks them up automatically and populates the environment variables in
the compose file as well as the container itself to source the API keys.

## Starting the Server

**Prerequisites**:

- `docker` and `docker compose` are installed on your system
- you have a `.env` file in the same directory as `docker-compose.yml` that
  contains properly set up environment variables
- you have looked over the [`data/config.yaml`](./data/config.yaml) file and it
  looks all right

Make sure you are in the same directory as the `docker-compose.yml` file and
simply run `docker compose up`. Docker will pull the image for you and spin up
the server. To detach from the logs and return to your terminal, press `d`.

If everything goes smoothly, you should now be able to access the proxy server
UI at `http://<your-server-ip>:4000/ui`. If not, check your firewall settings.
If issues persist, check the [LiteLLM
Docs](https://docs.litellm.ai/docs/proxy/docker_quick_start) for a more
comprehensive quick start guide.
