import json
import mido
import time
from pythonosc import udp_client
from threading import Thread




class MIDIhandler(Thread):
    def __init__(self):
        with open('settings.json', 'r') as f:
            self.settings = json.load(f)
        try:
            self.inport = mido.open_input('APC mini mk2 0')
            self.outport = mido.open_output('APC mini mk2 1')
        except OSError:
            print('no device plugged in')
            quit()
        self.fxrate = 0.2
        self.colorToUpdate = False

        ip=self.settings['eos_ip']['value']
        port=self.settings['eos_port']['value']

        self.osc = udp_client.SimpleUDPClient(ip,port,timeout=10)

        #introduce ourselves to the device
        self.outport.send(mido.Message.from_bytes([0xF0, 0x47, 0x7F, 0x4F, 0x60, 0x00, 0x04, 0x00, 0x00, 0x01, 0x00, 0xF7]))

        # Thread.__init__(self)
        # self.daemon = True
        # self.start()

    def reset(self):
        self.outport.send(mido.Message.from_bytes([0xF0, 0x47, 0x7F, 0x4F, 0x60, 0x00, 0x04, 0x00, 0x00, 0x01, 0x00, 0xF7]))
        self.sendSysExColor(0,63,0,0,0)
        for i in range(100,127):
            msg=mido.Message('note_on', note=i, velocity=0)
            self.outport.send(msg)

    def sendNote(self, channel, note, velocity):
        self.outport.send(mido.Message('note_on', channel=channel, note=note, velocity=velocity))

    def mapRange(self, num, inMin=0, inMax=127, outMin=0.0, outMax=1.0):
        return outMin + (((num - inMin) / (inMax - inMin)) * (outMax - outMin))

# rewrite this to be more generic than just color?
# that being said: color is the primary reason to mess around with sysex here...
    def sendSysExColor(self, noteStart, noteEnd, r, g, b):
        #msg = mido.Message.from_str([self.sysexMsg['start'] + self.sysexMsg['manufacturer'], self.sysexMsg['deviceID'], self.sysexMsg['productID'], self.sysexMsg['colorCommand'], self.sysexMsg['countMSB'], self.sysexMsg['countLSB'], self.sysexMsg['data'][0]['startPad'], self.sysexMsg['data'][0]['endPad'], self.sysexMsg['data'][0]['rH'], self.sysexMsg['data'][0]['rL'], self.sysexMsg['data'][0]['gH'], self.sysexMsg['data'][0]['gL'], self.sysexMsg['data'][0]['bH'], self.sysexMsg['data'][0]['bL'], self.sysexMsg['end']])
        #port.send(msg)

        match noteStart:
            case int():
                msgLength=1*8
                msg = [ 0x47, 0x7F, 0x4F, 0x24, 
                        0x00, msgLength,
                        noteStart, noteEnd,
                        r >> 7, r & 0x7F,
                        g >> 7, g & 0x7F,
                        b >> 7, b & 0x7F ]
                self.outport.send(mido.Message('sysex', data=msg))
            case list():
                msgLength=len(noteStart)*8
                msg = [ 0x47, 0x7F, 0x4F, 0x24, 
                        0x00, msgLength]

                # print('noteStart:',noteStart)
                for note in range(0,len(noteStart)):
                    # print('note:',note)
                    msg+=[  noteStart[note], noteEnd[note],
                            r >> 7, r & 0x7F,
                            g >> 7, g & 0x7F,
                            b >> 7, b & 0x7F ]
                
                self.outport.send(mido.Message('sysex', data=msg))

    def sendOSC(self, msg, arg=0):
        try:
            self.osc.send_message(msg,arg)
        except:
            print('sendOSC() encountered an error.')
            print('msg:',msg)
            print('arg:',arg)

    def noteToCoord(self,note):
        col = note%8
        # remove modulo, divide, reverse bc of how the json is structured, turn into an integer
        row = int(self.mapRange((note-col)/8,0,7,7,0))

        return (row,col)

    def getNoteColor(self,note):
        print('getNoteColor()')
        print('note:',note)
        row,col=self.noteToCoord(note)
        color = self.settings['inputs']['main'][row][col]['color']
        print("self.settings['inputs']['main'][row][col]['color']:",color)
        color = self.settings['colors'][color]
        print("self.settings['colors'][color]:",color)
        return color

    def handleButton(self,msg,arg):
        def buttonPress(osc_string,arg=arg):
            # print('i:',i,'j:',j)
            # print('index:',buttonIndex)
            if type(osc_string) is list:
                for string in osc_string:
                    self.sendOSC(string,arg=arg)
            else:
                self.sendOSC(osc_string,arg=arg)

        if msg.note > 63:
            for i, button in enumerate(self.settings['inputs']['bottom']):
                if 100+i == msg.note:
                    if button['osc_string']:
                        buttonPress(button['osc_string'], arg=not(arg))

        for i, row in enumerate(self.settings['inputs']['main'][::-1]):
            for j, button in enumerate(row):
                buttonIndex = i*8 + j
                if buttonIndex == msg.note:
                    self.updateButtonColor(msg.note,arg)
                    buttonPress(button['osc_string'])
                    # print(button)
                    # print('updateColor' in button)
                    if 'updateColor' in button:
                        self.colorToUpdate=button['updateColor']
                        print(self.colorToUpdate)
                    elif self.colorToUpdate:
                        self.updateSettingsColor(msg.note)
                        
    def handleFader(self,msg):
        for fader in self.settings['inputs']['faders']:
            if fader['index'] == str(msg.control):
                val=self.mapRange(msg.value)
                if type(fader['osc_string']) is list:
                    for string in fader['osc_string']:
                        self.sendOSC(string,val)
                else:
                    self.sendOSC(fader['osc_string'],val)

    def listen(self):
        for msg in self.inport:
            match msg.type:
                case 'note_on':
                    self.handleButton(msg,arg=1)
                case 'note_off':
                    self.handleButton(msg,arg=0)
                case 'control_change':
                    self.handleFader(msg)
                    
    def initColor(self):
        # gonna hard code this to the apcmini mkii for now
        # would have to change a few other assumptions to make this more generic, anyway

        # for input_key in self.settings['inputs']:
        #     inputs = self.settings['inputs'][input_key]

        #     if type(inputs) is list:
        #         for subset in inputs:
        #             if type(subset) is list:
        #                 for button in subset:
        #                     print(button)
        #             else:
        #                 print(subset)

        colors = self.settings['colors']
        inputs = self.settings['inputs']

        for i, row in enumerate(inputs['main'][::-1]):
            for j, button in enumerate(row):
                rgb = colors[button['color']]['inactive']
                index = i*8 + j

                self.sendSysExColor(index, index, rgb['red'], rgb['green'], rgb['blue'])
        for i, button in enumerate(inputs['side']):
            note=i+112
            if button['osc_string']:
                self.sendNote(0,note,127)
            else:
                self.sendNote(0,note,0)
        for i, button in enumerate(inputs['bottom']):
            note=i+100
            if button['osc_string']:
                self.sendNote(0,note,127)
            else:
                self.sendNote(0,note,0)
            
            # for input in input_key:
            #     print(input)

    def updateButtonColor(self,note, isActive):
        colors = self.settings['colors']
        inputs = self.settings['inputs']

        if note < 64:
            row,col = self.noteToCoord(note)
            button = inputs['main'][row][col]
            if button['color'] != 'inactive': # if we've enabled the button
                color = self.settings['colors'][button['color']]
                if isActive:
                    color = color['active']
                    self.sendSysExColor(note,note,color['red'],color['green'],color['blue'])
                else:
                    color = color['inactive']
                    self.sendSysExColor(note,note,color['red'],color['green'],color['blue'])
                                    

        elif note in range(100,107):
            pass
        elif note in range(112,119):
            pass

    def updateSettingsColor(self,note):
        print()
        print('updateSettingsColor()')
        print('note:',note)
        color=self.getNoteColor(note)
        print('color:',color)
        print('self.colorToUpdate:',self.colorToUpdate)
        print('before:',self.settings['colors'][self.colorToUpdate])
        self.settings['colors'][self.colorToUpdate].update(color)
        print('after:',self.settings['colors'][self.colorToUpdate])
        self.colorToUpdate=False
        self.initColor()

    def listenFXRate(self,faderIndex=56):
        # set the sleep time based on a fader level
        for msg in self.inport:
            # print('msg:',msg)
            if msg.is_cc():
                # print('control:',msg.control)
                # print('value:',msg.value)
                match msg.control:
                    case faderIndex:
                        # print(faderIndex)
                        self.fxrate=msg.value

    def cycle(self):
        with open('settings.json', 'r') as f:
            settings = json.load(f)
         
        while True:
            for i, row in enumerate(settings['inputs']['main']):
                for j, button in enumerate(row):
                    # print ('row: '+str(i)+', col: '+str(j))
                    # print('button: '+str(row))
                    note = i*8 + j
                    self.sendSysExColor(self.outport, note, note, 255,60,80)
                    # time.sleep(0.02)

            for i, row in enumerate(settings['inputs']['main']):
                for j, button in enumerate(row):
                    # print ('row: '+str(i)+', col: '+str(j))
                    # print('button: '+str(row))
                    note = i*8 + j
                    self.sendSysExColor(self.outport, note, note, 0,0,0)
                    # time.sleep(0.02)

    def cycleDiagonal(self, rgb=[255,255,255], rgb2=[0,0,0], rgb3=[0,0,0], loop=False):
        setfxRate=Thread(target=self.listenFXRate)
        setfxRate.start()

        match rgb:
            case dict():
                r = rgb['r']
                g = rgb['g']
                b = rgb['b']
            case list():
                r = rgb[0]
                g = rgb[1]
                b = rgb[2]
            case _:
                print('not an accepted value for rgb')

        match rgb2:
            case dict():
                r2 = rgb2['r']
                g2 = rgb2['g']
                b2 = rgb2['b']
            case list():
                r2 = rgb2[0]
                g2 = rgb2[1]
                b2 = rgb2[2]
            case _:
                print('not an accepted value for rgb2')

        match rgb3:
            case dict():
                r3 = rgb3['r']
                g3 = rgb3['g']
                b3 = rgb3['b']
            case list():
                r3 = rgb3[0]
                g3 = rgb3[1]
                b3 = rgb3[2]
            case _:
                print('not an accepted value for rgb3')

        noteArr = []
        # print('init noteArr:',noteArr)

        rowLen=len(self.settings['inputs']['main'])
        # print('rowLen:',rowLen)
        numOfButtons=len(self.settings['inputs']['main'][0])*rowLen
        # print('numOfButtons:',numOfButtons)

        noteArrPrev = []
        noteArrPrevPrev = []
        
        while True:
            for i in range(0,rowLen*2-2):
                # print('i:',i)

                noteArr = []

                for j in range(i%7,numOfButtons,7):
                    # print('j:',j)
                    noteArr.append(j%64)
                # print('noteArr:',noteArr)8
                self.sendSysExColor(noteArr,noteArr,r,g,b)
                if len(noteArrPrev):
                    self.sendSysExColor(noteArrPrev,noteArrPrev,r2,g2,b2)
                if len(noteArrPrevPrev):
                    self.sendSysExColor(noteArrPrevPrev,noteArrPrevPrev,r3,g3,b3)

                noteArrPrevPrev=noteArrPrev
                noteArrPrev=noteArr

                rate = self.mapRange(self.fxrate, 0, 127, 0.8, 0.02)

                time.sleep(rate)
                # time.sleep(0.1)
                # input('enter to continue')

            if (not loop): break
        # setfxRate.join()
       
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
        
