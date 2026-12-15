# La red de la nube: qué escucha, quién entra y por dónde

Regla: **lo único público es onixpin.com** (el portal y las apps de los clientes, por el túnel de Cloudflare) y el
WireGuard del Pin. Todo lo demás de la nube (tu panel, el puente, el walkie, los relevos, la administración) escucha
solo en `127.0.0.1` y en la IP de Tailscale de la nube. SSH sigue por internet con fail2ban (ver «SSH solo por
Tailscale» abajo).

## Mapa de puertos

| Puerto | Qué | Escucha en | Quién llega y por dónde |
|---|---|---|---|
| 8700 | Portal (onixpin.com) | 127.0.0.1 | Internet por el túnel de Cloudflare (sale del servidor, no abre nada). Tú también por Tailscale `https://<nube>.ts.net:9143` (tailscale serve) |
| 9000+ | La app de cada cliente | 127.0.0.1 | Internet por Cloudflare (`<cliente>.onixpin.com`) |
| 8780 | Tu app/panel (/opt/onix-nube) | 127.0.0.1 + IP de Tailscale | Tú: `https://<nube>.ts.net:8443` (tailscale serve) o `http://<ip-tailscale>:8780`; y, en modo Cloudflare, `https://alex.onixpin.com` por el túnel (clientes.py publicar_dueno) |
| 8766 | Puente de tu Ónix de la nube (nube_onix) | 127.0.0.1 + IP de Tailscale + 10.77.0.1 | Tu panel (127.0.0.1), tus compus por Tailscale, el Pin por WireGuard |
| 8779 | Relevo del túnel de tus compus | 127.0.0.2, 127.0.0.3, 127.77.x.y | Solo la misma máquina (el panel le pide a tus compus por ahí) |
| 8770 | Walkie | 127.0.0.1 | Solo la misma máquina |
| 51820/udp | WireGuard del Pin | todas (a propósito) | El Pin; sin llave dada de alta no contesta nada |
| 41641/udp | Tailscale | todas (a propósito) | Tailscale |
| 22 | SSH | todas | Tú (por Tailscale normalmente). Con fail2ban |
| 6080, 3389, 5900 | Escritorio remoto | IP de Tailscale / 127.0.0.1 | Tú por Tailscale (cerrar_puertos.sh) |

## Lo que cambió

- **servidor.py** (tu panel) y el **puente de pin.py** en la nube ya no abren `0.0.0.0`: abren `127.0.0.1` y, en
  cuanto Tailscale está arriba, su IP privada (se busca cada 20 s, así sobreviven a un reinicio del servidor aunque
  Tailscale tarde). El puente además abre `10.77.0.1` para el Pin, como antes. Los clientes no cambian (ya eran
  `127.0.0.1`). Código: `nube/escuchar.py`.
- **Firewall del sistema** (además del de Oracle): una cadena `ONIX-ENTRADA` hasta arriba de INPUT deja pasar solo
  lo de la misma máquina, lo ya abierto, Tailscale, WireGuard del Pin, ICMP, DHCP y SSH (y 80/443 si usas Caddy);
  lo demás se tira. `SUBIR_A_NUBE` lo pone con red de seguridad: si en 10 minutos no se confirma desde una
  conexión SSH **nueva**, se quita solo. El script confirma solo al final.
- **El portal ya no es root**: corre como `onix-portal`, con el disco de solo lectura salvo `/opt/onix/portal`
  (su base `cuentas.db`), sin capacidades, sin ver /home. Lo único de root (dar de alta y de baja una Ónix) lo hace
  `onix-portal-ayudante`, que solo acepta esas dos operaciones con un nombre válido, del usuario del portal, con tope
  por hora y nunca sobre tu Ónix. Lo instala `clientes.py actualizar` (o sea `SUBIR_A_CLIENTES`); si el portal no
  contesta así, regresa solo la unidad de antes.
- **Tu app por onixpin.com**: en modo Cloudflare tu panel también abre en `https://alex.onixpin.com` (el portal te
  manda ahí al entrar). Tu SSH, el puente, el walkie y la administración siguen solo por Tailscale.

## Revisar

    sudo onix-admin puertos        # qué escucha en dónde; «AVISO» si algo quedó abierto a todas sin querer
    sudo iptables -S ONIX-ENTRADA  # las reglas de entrada
    systemctl status onix-portal onix-portal-ayudante

## Si algo deja de funcionar (cómo volver atrás)

| Qué falla | Qué correr (con tu usuario alex, por Tailscale) |
|---|---|
| Algo ya no llega a la nube (red) | `sudo onix-admin escuchar-todas` (vuelve a 0.0.0.0). Para regresar a lo privado: `sudo onix-admin escuchar-privado` |
| El firewall tapa algo | `sudo onix-admin firewall-quitar` (quedan las reglas de siempre de Oracle) |
| El portal sin root falla | `sudo python3 /opt/onix/codigo/nube/clientes.py asegurar-portal` lo reintenta y, si no contesta, regresa solo a la unidad de root. A mano: `journalctl -u onix-portal -u onix-portal-ayudante -n 80` |
| Te quedaste sin SSH | Consola de Oracle (Instance › Console connection) y `sudo onix-admin firewall-quitar` |

## SSH solo por Tailscale (paso manual)

No se hace solo: si Tailscale se cae, te quedarías sin SSH (solo con la consola de Oracle). Cuando quieras:

1. Entra por Tailscale: `ssh alex@100.64.0.10`
2. `sudo onix-admin firewall ssh-tailscale` (si Tailscale no está arriba, no lo cierra)
3. **Desde otra terminal**, en menos de 10 minutos: `ssh alex@100.64.0.10 sudo onix-admin firewall-confirmar`.
   Si esa conexión nueva no entra, no confirmes: en 10 minutos se regresa solo.
4. Ojo: el próximo `SUBIR_A_NUBE` vuelve a poner el firewall normal (SSH por internet). Para dejarlo fijo, corre el
   paso 2 y 3 después de cada subida, o pídeme que lo haga la opción por defecto.
