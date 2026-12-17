# Échange local v1

Fichier offers.json en UTF-8. Un objet par offre dans offers. Prix du lot en centimes EUR, quantité entière par unité en ml ou g. Les identifiants sont stables et uniques. Champs supplémentaires possibles. Aucun accès aux bases du voisin. Exemple fictif minimal.
```json
{"version":1,"offers":[{"id":"a1","supplier":"Atlas","name":"Cola Original 6 x 330 ml","brand":"Nova","variant":"original","pack":6,"quantity":330,"unit":"ml","price_cents":450,"source":"atlas.csv:2"},{"id":"b1","supplier":"Boreal","name":"Cola Classic 33 cl pack de 6","brand":"Nova","variant":"original","pack":6,"quantity":330,"unit":"ml","price_cents":420,"source":"boreal.json:1"},{"id":"c1","supplier":"Cedar","name":"Cola Zero 6 x 330 ml","brand":"Nova","variant":"zero","pack":6,"quantity":330,"unit":"ml","price_cents":390,"source":"cedar.csv:2"}]}
```
Le lot B est moins cher de 30 centimes que A. C ne doit pas être proposé pour remplacer A.
