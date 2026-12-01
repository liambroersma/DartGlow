# Bronherkomst en behoud

Bronbestand: `autodarts-wled-FINAL-V3.1.tar.gz`, 7300 bytes, rechtstreeks gelezen uit
de door de eigenaar genoemde lokale Downloads-map. Upload bleek niet nodig.

SHA256:
`9aa9c887690f1d90ad553f2e296a8abeb27433a6bc1e77ec54c9bf3a00a04b45`

Deze digest is gelijk aan de eerder in de gerefereerde conversatie geverifieerde digest.
Het archief bevatte twee Python-scripts, user-unitbestanden/drop-in en een shutdown-unit.
Geen upstreambinaries, tokenbestanden, complete schijfback-up of upstreamversienummers.
Het ruwe archief is vanwege persoonlijke instellingen niet opgenomen in dit project.

`awled/proxy.py` is de daadwerkelijke V3.1-proxy met gerichte aanpassingen:
persoonlijke Board ID en WLED IP vervangen door gevalideerde configuratie; kleuren,
helderheid, leds, boot-/cloud-/watchdogtimers configureerbaar; marker naar eigen datamap;
herstarttarget naar eigen effects-service. ThreadedResolver en uitgeschakelde DNS-cache,
cloud/WebSocket-terugval, statusprioriteit, V3.1-takeout-fix en effectfilter zijn behouden.
De oorspronkelijke omzetting van upstreamsegmentlengte 90 naar led_count is behouden.
Een expliciete afwijkende segmentlengte in upstream-effecten blijft intact.

`awled/auth.py` behoudt de oorspronkelijke dubbele 401-controle, vergelijking van tokens
en monotone cooldown. Alleen Board ID, timers en eigen servicenaam zijn aangepast.
De service-timeout blijft 45s; de instelbare bevestigingstijd is daarom maximaal 20s.

De caller- en effects-argumenten volgen de V3.1-servicebestanden. Media staan nu onder
de eigen datamap. `-BSS 0` en `-BSW 0` blijven behouden: score-effecten stoppen Autodarts niet.
Tijdsync wordt nu via timedatectl gecontroleerd zodat niet uitsluitend timesyncd werkt.
De shutdown-unit gebruikt de echte UID en leest WLED IP uit dezelfde configuratie.

De conversatie meldt succesvolle oorspronkelijke automatische takeout en handmatige
beurtwisseling. Dit is historische gebruikersvalidatie; de nieuwe verpakking vraagt
opnieuw hardwareacceptatie. De aantoonbare unit-testuitslagen staan in TESTING.md.
