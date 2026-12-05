# Midi Controller Bridge for OSC

You'll notice that the `settings.json` example included is pretty tailored for a specific midi controller (Akai APCmini mkII), and for a particular ETC Eos showfile. Do as you will.

I've also only been developing in Win11, but down the line hope to make it cross platform. Raspberry Pi compatibility is high on my wishlist.

If you want to try it out:

```
copy settings.json.example to settings.json
input the IP and port to send OSC to
modify colors and presets to suit your aesthetic, controller, and osc message needs
pip install -f requirements.txt
python app.py
```

to quit, you'll have to ctrl-c twice.

as long as you've got your port settings correct, everything should work. if it doesn't, double check that your midi and osc settings are correct in the json.