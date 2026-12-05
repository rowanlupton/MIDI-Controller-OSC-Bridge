import json
import mido
import time
from pythonosc import udp_client
from threading import Thread



class OSCHandler():
    def __init__(self,settings):
        ip=settings['osc_ip']['value']
        port=settings['osc_rx_port']['value']

        self.osc = udp_client.SimpleUDPClient(ip,port,timeout=10)

    def sendMessage(self, msg, arg=0):
        try:
            self.osc.send_message(msg,arg)
        except:
            print('sendOSC() encountered an error.')
            print('msg:',msg)
            print('arg:',arg)



class MIDIhandler(Thread):
    def __init__(self):
        with open('settings.json', 'r') as f:
            self.settings = json.load(f)

        self.inport = False
        while not self.inport:
            inport=self.settings['midi_inport']['value']
            outport=self.settings['midi_outport']['value']
            try:
                self.inport = mido.open_input(inport)
                self.outport = mido.open_output(outport)
            except OSError:
                print('no device plugged in')
                time.sleep(1)
        
        self.osc=OSCHandler(self.settings)

        self.colorToUpdate = False
        self.shift = False

    def reloadSettings(self):
        with open('settings.json', 'r') as f:
            self.settings = json.load(f)
        self.initColor()

    def reset(self):
        self.outport.send(mido.Message.from_bytes([0xF0, 0x47, 0x7F, 0x4F, 0x60, 0x00, 0x04, 0x00, 0x00, 0x01, 0x00, 0xF7]))
        self.sendSysExColor(0,63,0,0,0)
        for i in range(100,127):
            msg=mido.Message('note_on', note=i, velocity=0)
            self.outport.send(msg)

    def sendNote(self, channel, index, velocity):
        self.outport.send(mido.Message('note_on', channel=channel, note=index, velocity=velocity))

    def mapRange(self, num, inputMin=0, inputMax=127, outputMin=0.0, outputMax=1.0):
        return outputMin + (((num - inputMin) / (inputMax - inputMin)) * (outputMax - outputMin))

    def sendSysExColor(self, noteStart, noteEnd, r, g, b):
        # rewrite this to be more generic than just color?
        # that being said: color is the primary reason to mess around with sysex here...

        # make sure they're all integers
        try:
            r,g,b=list(map(int,[r,g,b]))
        except:
            print('cannot send non-numbers via sysex. integer conversion failed')
        
        match noteStart:
            case int():
                msgLength=1*8
                msg = [ 0x47, 0x7F, 0x4F, 0x24, 
                        0x00, msgLength,
                        noteStart, noteEnd,
                        r >> 7, r & 127,
                        g >> 7, g & 127,
                        b >> 7, b & 127 ]
                self.outport.send(mido.Message('sysex', data=msg))
            case list():
                msgLength=len(noteStart)*8
                msg = [ 0x47, 0x7F, 0x4F, 0x24, 
                        0x00, msgLength]

                # print('noteStart:',noteStart)
                for note in range(0,len(noteStart)):
                    # print('note:',note)
                    msg+=[  noteStart[note], noteEnd[note],
                            r >> 7, r & 127,
                            g >> 7, g & 127,
                            b >> 7, b & 127 ]
                
                self.outport.send(mido.Message('sysex', data=msg))

    def filterInputs(self,key,value):
        notes = []
        for n in self.settings['inputs']:
            if key in n:
                if n[key] == value: notes.append(n)
        return notes

    def getNoteColor(self,note):
        return self.settings['colors'][note['color']]

    def getRGB(self,color):
        rgb=['r','g','b']
        for i, key in enumerate(rgb):
            rgb[i] = color[key]

        return rgb

    def initColor(self):
        for note in [b for b in self.filterInputs('type','rgb-pad')]:
            index=note['note']
            r,g,b = self.getRGB(self.getNoteColor(note)['inactive'])
            
            self.sendSysExColor(index,index,r,g,b)

        for note in [b for b in self.filterInputs('type','monocolor-button')]:
            index=note['note']
            if 'osc_string' in note and note['osc_string']:
                self.sendNote(0,index,127)
            else:
                self.sendNote(0,index,0)

    def updateButtonColor(self,note,isActive):
        if note['color'] != 'unused':
            if isActive:
                isActive='active'
            else:
                isActive='inactive'
                
            r,g,b = self.getRGB(self.getNoteColor(note)[isActive])
            index = note['note']
            self.sendSysExColor(index,index,r,g,b)

    def toggleFlash(self,note):
        # no need to operate on the "flash" variable in the main settings
        # this function simply reverses the basic settings
        # ** currently the program ignore `"flash": 1`, but we'll add the functionality
        index=note['note']
        if not note['flash']: self.sendNote(0,index,2)
        else: self.sendNote(0,index,1)

    def updateSettingsColor(self,note):
        color=self.getNoteColor(note)
        self.settings['colors'][self.colorToUpdate].update(color)
        self.colorToUpdate=False
        self.initColor()

    def handleCC(self,msg):
        val = self.mapRange(msg.value)
        for control_channel in self.filterInputs('cc', msg.control):
            if 'osc_string' in control_channel:
                if type(control_channel['osc_string']) == list:
                    for string in control_channel['osc_string']:
                        self.osc.sendMessage(string,val)
                else:
                    self.osc.sendMessage(control_channel['osc_string'],val)

    def handleNoteIn(self,msg,arg):
        arg=int(arg) # osc arguments have to be int for pythonosc

        for note in self.filterInputs('note',msg.note):
            if 'function' in note:
                match note['function']:
                    case 'shift':
                        if arg: self.shift=True
                        else: self.shift=False
                    case 'toggleFlash':
                        self.toggleFlash(note)

            
            if not self.shift:
                if 'color' in note:
                    self.updateButtonColor(note,isActive=arg)
                
                if 'osc_string' in note :
                    osc_string=note['osc_string']
                    if type(osc_string) is list:
                        for string in osc_string: self.osc.sendMessage(string,arg=arg)
                    else:
                        self.osc.sendMessage(osc_string,arg=arg)

                if 'update_color' in note:
                    self.colorToUpdate=note['update_color']
                elif self.colorToUpdate:
                    self.updateSettingsColor(note)
            else:
                if 'shift_function' in note and note['shift_function'] == 'reloadSettings':
                    self.reloadSettings()

    def listen(self):
        for msg in self.inport:
            match msg.type:
                case 'note_on' | 'note_off':
                    arg=0
                    if msg.type=='note_on': arg=1
                    self.handleNoteIn(msg,arg)
                case 'control_change':
                    self.handleCC(msg)
                    
    def run(self):
        self.initColor()
        listener = Thread(target=self.listen)
        listener.start()
        listener.join()



try:
    app=MIDIhandler()
    app.run()
except KeyboardInterrupt, EOFError:
    print()
    print('terminating program')
    print('press ctrl-c again')
        
