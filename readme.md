# Midi Controller Bridge for OSC

Currently this is pretty tailored to the Akai APCmini MKII, because that's the controller I'm writing it for. You'll notice that the `settings.json` example included is pretty tailored for a particular ETC Eos showfile. Do as you will.

I've also only been developing in Win11, but down the line hope to make it cross platform. Raspberry Pi compatibility is high on my wishlist.

There's a lot of work that needs to be done; this is the fruit of a few days of hyperfocus. It's not a well packaged application by any means. If you want to try it out:

```
[I would do this in a virtualenv]
pip install from requirements
copy settings.json.example to settings.json
python app.py
```

to quit, you'll have to ctrl-c twice.

you've gotta have the midi device plugged in when you start the program.

then you press buttons and things! easy peasy. open eos and set up some subs and color palettes in the indicated slots from the settings file. I'll provide a sample showfile someday to play with, maybe...