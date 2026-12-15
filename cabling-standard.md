# Cabling and labelling standard (used by the patching schedule)

## Labels
- **Patch panel ports:** `PP<panel>-<port>`, e.g. `PP1-05` (copper), `FP<panel>-<port>` for fibre.
- **Switch end of a patch lead:** `<switch>-<port> / <panel port>`, e.g. `ACC-SW03-Gi1/0/5 / PP1-05`.
- Label **both ends** of every lead, 5–10 cm from the connector, wrap-around labels that read left to right.
- The switch port description always contains the panel port (`description Phone+PC Office 3 - PP1-05`), so the config, the label and the patching schedule agree.

## Patch lead colours
| Colour | Use |
|---|---|
| Blue | User data (PCs, printers) |
| Yellow | Voice (phone + PC) |
| Red | CCTV / security devices |
| Green | Wireless access points |
| Black | Uplinks / inter-switch (copper) |
| Aqua / yellow fibre | Multimode / single-mode fibre uplinks |

## Installation and testing
- Cat6 U/UTP for horizontal runs; keep runs under 90 m permanent link + 10 m patch leads.
- Respect bend radius (4× cable diameter for Cat6), no tight cable ties: velcro in the rack.
- Test every new or re-terminated run with a cable tester: wiremap (opens, shorts, reversed / split pairs) and length; record the result against the panel port.
- Fibre: inspect and clean connectors before every connection; check the SFP type (SR/LR, MM/SM) matches the fibre.
- Keep the patching schedule up to date after every move, add or change; it is the record the next engineer relies on.
