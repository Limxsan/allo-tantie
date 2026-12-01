import React, { useState, useEffect, useRef, useCallback } from 'react';
import {
  View, Text, Image, Pressable, ScrollView, Modal, StyleSheet, Platform, StatusBar,
  TextInput, KeyboardAvoidingView, Linking, AppState, Animated, BackHandler, PanResponder, useWindowDimensions,
} from 'react-native';
import * as SecureStore from 'expo-secure-store';
import * as Speech from 'expo-speech';
import * as Location from 'expo-location';
import * as SMS from 'expo-sms';
import Constants from 'expo-constants';
import {
  useAudioRecorder, useAudioRecorderState, useAudioPlayer, useAudioPlayerStatus,
  RecordingPresets, setAudioModeAsync, requestRecordingPermissionsAsync,
} from 'expo-audio';
import { useFonts, PlayfairDisplay_700Bold } from '@expo-google-fonts/playfair-display';
import { SERVER_URL } from './config';

const guard = { busy: false };

/* Palette alignée sur la maquette */
const C = {
  bg: '#FFF6E6', card: '#FFFFFF', ink: '#2B1D14', muted: '#6B5A48', line: '#EEDCBC',
  green: '#1D5E3E', green2: '#2E8B57', greenSoft: '#DDEFE1', greenDeep: '#154A32',
  orange: '#F28A1E', orangeSoft: '#FFE3C0',
  red: '#D7352B', redSoft: '#FCE0DB',
  out: '#E9DCC4',
};
const SERIF = 'PlayfairDisplay_700Bold';
const TOP = Platform.OS === 'ios' ? 62 : (StatusBar.currentHeight || 28) + 18;
const LOGO = require('./assets/logo.png');
const MARK = require('./assets/mark.png');
const MARK_RATIO = 620 / 488;

const ICONS = {
  mic: require('./assets/icon-mic.png'),
  chat: require('./assets/icon-chat.png'),
  book: require('./assets/icon-book.png'),
  pin: require('./assets/icon-pin.png'),
  home: require('./assets/icon-home.png'),
  user: require('./assets/icon-user.png'),
  phone: require('./assets/icon-phone.png'),
  lock: require('./assets/icon-lock.png'),
  x: require('./assets/icon-x.png'),
  signout: require('./assets/icon-signout.png'),
  settings: require('./assets/icon-settings.png'),
  chev: require('./assets/icon-chev.png'),
  back: require('./assets/icon-back.png'),
  shield: require('./assets/icon-shield.png'),
  check: require('./assets/icon-check.png'),
  send: require('./assets/icon-send.png'),
  play: require('./assets/icon-play.png'),
  wa: require('./assets/icon-chat.png'), // fallback shape
};

const LANGS = [
  ['fr', 'Français', '« Bonjour, je suis Tantie. »'],
  ['di', 'Dioula', '« I ni sɔgɔma, ne ye Tantie ye. »'],
  ['ba', 'Baoulé', 'Réponses audio validées'],
];
const FICHES = {
  foyer: [
    ['Mon conjoint me frappe : que dit la loi ?', '1 min 20'],
    ['Rester dans la maison avec les enfants', '1 min 05'],
    ['Porter plainte sans témoin', '1 min 30'],
    ['Le mariage forcé est interdit', '0 min 55'],
  ],
  corps: [
    ['Après un viol : les 72 premières heures', '1 min 45'],
    ['Le certificat médical est gratuit', '0 min 50'],
    ["L'excision est un crime", '1 min 10'],
  ],
  argent: [
    ['Mon conjoint garde tout mon argent', '1 min 15'],
    ['Ma part d’héritage comme veuf ou veuve', '1 min 35'],
    ['La pension pour les enfants', '1 min 20'],
  ],
};
const CATS = [['foyer', 'Au foyer'], ['corps', 'Mon corps'], ['argent', 'Argent']];
const CITIES = ['Abidjan', 'Bouaké', 'Yamoussoukro', 'Korhogo', 'San-Pédro', 'Man'];
const EXIT_KINDS = [
  ['meteo', 'Météo'],
  ['sport', 'Sport'],
  ['regles', 'Mon cycle'],
  ['recettes', 'Recettes'],
];

const PIN_KEY = 'allotantie_pin';
const CONTACT_KEY = 'allotantie_contact';
const EXIT_KEY = 'allotantie_exit';
const attempt = { fails: 0, until: 0 };

const URGENT_RE = /(tue|tuer|mourir|menace|frapp|coup|viol|danger|couteau|arme|sang|bless)/i;
const FAMILY_RE = /(conjoint|mari|homme|frapp|coup|chass|maison|enfant|violence|menace)/i;

function localReply(text) {
  const urgent = URGENT_RE.test(text);
  const head = urgent ? 'Si vous êtes en danger maintenant, appelez le 1308 : c’est gratuit, jour et nuit. ' : '';
  if (FAMILY_RE.test(text)) {
    return {
      text: head + 'Vous n’êtes pas seule, et ce n’est pas de votre faute. La loi vous permet de demander au juge une ordonnance de protection, sans certificat médical. Le juge peut éloigner votre conjoint et vous laisser le logement avec les enfants.',
      source: 'Loi n° 2021-894 · fiche J-03',
    };
  }
  return {
    text: head + 'Je vous écoute, et ce que vous me dites reste entre nous. Je n’ai pas de réponse précise pour l’instant. Les fiches « Mes droits » peuvent vous aider, et une conseillère répond au 1308, jour et nuit.',
    source: null,
  };
}

function serverUrl() {
  if (SERVER_URL) return SERVER_URL.replace(/\/$/, '');
  const host = ((Constants.expoConfig && Constants.expoConfig.hostUri) || '').split(':')[0];
  return /^\d{1,3}(\.\d{1,3}){3}$/.test(host) ? 'http://' + host + ':3000' : '';
}

function Press({ style, onPress, children, ...rest }) {
  return (
    <Pressable
      style={({ pressed }) => [style, pressed && { opacity: 0.82 }]}
      onPress={onPress}
      {...rest}
    >
      {children}
    </Pressable>
  );
}

/* Icônes PNG teintables (palette app) */
function Ico({ n, size = 22, color = C.ink }) {
  const src = ICONS[n];
  if (!src) return <Text style={{ fontSize: size, color }}>•</Text>;
  return (
    <Image
      source={src}
      style={{ width: size, height: size, tintColor: color }}
      resizeMode="contain"
    />
  );
}

function greeting() {
  const h = new Date().getHours();
  if (h < 12) return 'Bonjour. Vous êtes en sécurité ici.';
  if (h < 18) return 'Bon après-midi. Vous êtes en sécurité ici.';
  return 'Bonsoir. Vous êtes en sécurité ici.';
}

/* ------------------------------ LOCK ------------------------------- */
function Lock({ mode, saved, onDone, onCancel }) {
  const [phase, setPhase] = useState(mode === 'enter' ? 'enter' : mode === 'change' ? 'old' : 'new');
  const [digits, setDigits] = useState('');
  const [first, setFirst] = useState('');
  const [err, setErr] = useState('');
  const [fails, setFails] = useState(attempt.fails);
  const [until, setUntil] = useState(attempt.until);
  const [now, setNow] = useState(Date.now());

  useEffect(() => {
    if (until <= Date.now()) return undefined;
    const id = setInterval(() => {
      setNow(Date.now());
      if (Date.now() >= until) clearInterval(id);
    }, 500);
    return () => clearInterval(id);
  }, [until]);

  const wait = Math.max(0, Math.ceil((until - now) / 1000));
  const titles = {
    enter: 'Entrez votre code',
    old: 'Entrez votre code actuel',
    new: 'Choisissez un code à 4 chiffres',
    confirm: 'Confirmez votre code',
  };

  const press = (d) => {
    if (wait > 0) return;
    const v = digits + d;
    if (v.length < 4) {
      setDigits(v);
      setErr('');
      return;
    }
    setDigits('');
    if (phase === 'enter' || phase === 'old') {
      if (v === saved) {
        attempt.fails = 0;
        attempt.until = 0;
        setErr('');
        setFails(0);
        if (phase === 'enter') onDone(v);
        else setPhase('new');
        return;
      }
      const f = fails + 1;
      if (f >= 5) {
        attempt.fails = 0;
        attempt.until = Date.now() + 30000;
        setFails(0);
        setUntil(Date.now() + 30000);
        setNow(Date.now());
        setErr('');
      } else {
        attempt.fails = f;
        setFails(f);
        setErr('Code incorrect (' + (5 - f) + ' essai' + (5 - f > 1 ? 's' : '') + ' restant' + (5 - f > 1 ? 's' : '') + ')');
      }
    } else if (phase === 'new') {
      setFirst(v);
      setPhase('confirm');
      setErr('');
    } else if (v === first) onDone(v);
    else {
      setPhase('new');
      setErr('Les deux codes ne correspondent pas. Recommencez.');
    }
  };

  return (
    <View style={ls.root}>
      <Text style={ls.title}>{titles[phase]}</Text>
      <Text style={ls.hint}>Code secret pour protéger l’app</Text>
      <View style={ls.dots}>
        {[0, 1, 2, 3].map((i) => (
          <View key={i} style={[ls.dot, i < digits.length && ls.dotOn]} />
        ))}
      </View>
      <Text style={ls.err}>
        {wait > 0 ? 'Trop d’essais. Réessayez dans ' + wait + ' s' : err || ' '}
      </Text>
      <View style={ls.pad}>
        {['1', '2', '3', '4', '5', '6', '7', '8', '9', '', '0', '⌫'].map((k, i) =>
          k === '' ? (
            <View key={i} style={ls.key0} />
          ) : (
            <Press key={i} style={ls.key} onPress={() => (k === '⌫' ? setDigits(digits.slice(0, -1)) : press(k))}>
              <Text style={ls.keyT}>{k}</Text>
            </Press>
          )
        )}
      </View>
      {mode === 'change' && (
        <Press onPress={onCancel} style={{ marginTop: 18, padding: 8 }}>
          <Text style={{ color: C.muted, fontSize: 14, fontWeight: '700' }}>Annuler</Text>
        </Press>
      )}
    </View>
  );
}

const ls = StyleSheet.create({
  root: { flex: 1, backgroundColor: C.bg, alignItems: 'center', justifyContent: 'center', paddingTop: TOP, paddingBottom: 24 },
  title: { fontSize: 20, fontWeight: '800', color: C.green },
  hint: { fontSize: 13, color: C.muted, marginTop: 4 },
  dots: { flexDirection: 'row', gap: 16, marginTop: 18 },
  dot: { width: 16, height: 16, borderRadius: 8, borderWidth: 2, borderColor: C.green },
  dotOn: { backgroundColor: C.green },
  err: { minHeight: 28, marginTop: 10, color: C.red, fontSize: 13, textAlign: 'center', paddingHorizontal: 24, fontWeight: '600' },
  pad: { width: 264, flexDirection: 'row', flexWrap: 'wrap', gap: 14, justifyContent: 'center', marginTop: 8 },
  key: { width: 72, height: 72, borderRadius: 36, backgroundColor: C.orangeSoft, alignItems: 'center', justifyContent: 'center' },
  key0: { width: 72, height: 72 },
  keyT: { fontSize: 26, color: C.ink, fontWeight: '700' },
});

/* ------------------------------ DECOY ------------------------------ */
function Decoy({ kind }) {
  if (kind === 'sport') {
    return (
      <View style={[dc.root, { backgroundColor: '#0E2A1F' }]}>
        <View style={dc.row}>
          <Text style={[dc.h, { color: '#fff' }]}>Football</Text>
          <View style={dc.ball}><Text style={{ fontSize: 26 }}>⚽</Text></View>
        </View>
        <Text style={{ color: '#fff', opacity: 0.7, marginTop: 12, fontWeight: '700' }}>Championnat · Journée 12</Text>
        {[
          ['ASEC Mimosas', '2 – 1', 'Africa Sports', '67’ · En direct', true],
          ['Stade d’Abidjan', '0 – 0', 'SOA', 'Mi-temps', false],
          ['San Pédro FC', '1 – 1', 'Racing Club', 'Terminé', false],
          ['Bouaké FC', '3 – 0', 'Korhogo FC', 'Terminé', false],
        ].map(([a, s, b, st, live], i) => (
          <View key={i} style={dc.match}>
            <Text style={dc.mt}>{a}</Text>
            <Text style={dc.ms}>{s}</Text>
            <Text style={[dc.mt, { textAlign: 'right' }]}>{b}</Text>
            <Text style={[dc.mst, live && { color: '#6EE7A0', opacity: 1 }]}>{st}</Text>
          </View>
        ))}
      </View>
    );
  }

  if (kind === 'regles') {
    return (
      <View style={[dc.root, { backgroundColor: '#FDE8EE' }]}>
        <Text style={{ fontSize: 24, fontWeight: '800', color: '#4A1F2E' }}>Mon cycle</Text>
        <Text style={{ opacity: 0.7, marginTop: 2, color: '#4A1F2E' }}>Aujourd’hui</Text>
        <View style={dc.ring2}>
          <Text style={{ fontSize: 15, opacity: 0.7 }}>Jour</Text>
          <Text style={{ fontSize: 54, fontWeight: '800', lineHeight: 58, color: '#4A1F2E' }}>14</Text>
          <Text style={{ fontSize: 14, opacity: 0.7 }}>sur 28</Text>
        </View>
        <Text style={{ textAlign: 'center', fontWeight: '700', marginTop: 18, color: '#4A1F2E' }}>Prochaines règles dans 14 jours</Text>
        <Text style={{ textAlign: 'center', opacity: 0.7, marginTop: 4, color: '#4A1F2E' }}>Ovulation probable dans 2 jours</Text>
        <View style={dc.wk}>
          {['L', 'M', 'M', 'J', 'V', 'S', 'D'].map((d, i) => (
            <View key={i} style={[dc.wd, i === 3 && dc.wdOn]}>
              <Text style={{ fontWeight: '700', color: i === 3 ? '#fff' : '#4A1F2E' }}>{d}</Text>
            </View>
          ))}
        </View>
      </View>
    );
  }

  if (kind === 'recettes') {
    return (
      <View style={[dc.root, { backgroundColor: '#FFF8EE' }]}>
        <Text style={{ fontSize: 14, fontWeight: '700', opacity: 0.7, color: '#3A2A1A' }}>Recette du jour</Text>
        <Text style={{ fontSize: 26, fontWeight: '800', color: '#3A2A1A', marginTop: 4 }}>Attiéké poisson</Text>
        <View style={dc.dish}><Text style={{ fontSize: 64 }}>🐟</Text></View>
        <Text style={{ fontWeight: '800', marginTop: 8, color: '#3A2A1A' }}>Ingrédients</Text>
        {['Attiéké 500 g', 'Poisson braisé', 'Tomates, oignons', 'Huile de palme', 'Piment'].map((x, i) => (
          <Text key={i} style={{ marginTop: 6, color: '#3A2A1A', fontSize: 15 }}>•  {x}</Text>
        ))}
      </View>
    );
  }

  // meteo (défaut)
  return (
    <View style={[dc.root, { backgroundColor: '#CFE6F7' }]}>
      <Text style={{ fontSize: 18, fontWeight: '700', color: '#123' }}>Abidjan</Text>
      <Text style={{ fontSize: 84, fontWeight: '300', color: '#123', marginTop: 4 }}>29°</Text>
      <Text style={{ color: '#234', fontSize: 16 }}>Ensoleillé · Max 31° Min 24°</Text>
      <View style={dc.sun} />
    </View>
  );
}

const dc = StyleSheet.create({
  root: { flex: 1, paddingTop: TOP + 20, paddingHorizontal: 24 },
  row: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between' },
  h: { fontSize: 26, fontWeight: '800' },
  ball: { width: 48, height: 48, borderRadius: 24, backgroundColor: '#1C4A37', alignItems: 'center', justifyContent: 'center' },
  match: {
    marginTop: 10, backgroundColor: '#16392B', borderRadius: 18, padding: 14,
    flexDirection: 'row', flexWrap: 'wrap', alignItems: 'center',
  },
  mt: { flex: 1, color: '#fff', fontWeight: '700', fontSize: 14 },
  ms: { color: '#fff', fontWeight: '800', fontSize: 22, marginHorizontal: 8 },
  mst: { width: '100%', textAlign: 'center', color: '#fff', opacity: 0.7, fontSize: 12, marginTop: 4, fontWeight: '600' },
  ring2: {
    width: 190, height: 190, borderRadius: 95, marginTop: 26, alignSelf: 'center',
    backgroundColor: '#fff', borderWidth: 12, borderColor: '#F4A3B8',
    alignItems: 'center', justifyContent: 'center',
  },
  wk: { flexDirection: 'row', justifyContent: 'space-between', marginTop: 26, paddingHorizontal: 8 },
  wd: { width: 38, height: 38, borderRadius: 19, backgroundColor: '#fff', alignItems: 'center', justifyContent: 'center' },
  wdOn: { backgroundColor: '#E8628A' },
  dish: {
    width: 150, height: 150, borderRadius: 75, backgroundColor: '#FFE3B8',
    alignItems: 'center', justifyContent: 'center', alignSelf: 'center', marginTop: 18,
  },
  sun: { width: 80, height: 80, borderRadius: 40, backgroundColor: '#FFD15C', marginTop: 28, alignSelf: 'center' },
  pr: { marginTop: 30, fontSize: 12, opacity: 0.7, textAlign: 'center' },
});

/* ------------------------------ HOME ------------------------------- */
function Home({ go, lang, openLang, startListen, contact }) {
  return (
    <ScrollView style={s.sc} contentContainerStyle={{ paddingBottom: 24 }} showsVerticalScrollIndicator={false}>
      <View style={s.bar}>
        <Press style={s.sm} onPress={openLang}>
          <Text style={{ fontWeight: '800', fontSize: 13 }}>{lang[1]}</Text>
          <Ico n="chev" size={14} color={C.muted} />
        </Press>
      </View>

      <Text style={[s.t, { marginTop: 18, fontSize: 15 }]}>{greeting()}</Text>
      <Text style={s.h1}>Ici, personne{'\n'}ne vous juge.</Text>

      <Press style={s.sosCard} onPress={() => go('alert')} accessibilityRole="button" accessibilityLabel="Je suis en danger">
        <View style={s.sosRing}>
          <Ico n="shield" size={42} color="#fff" />
        </View>
        <Text style={s.sosT}>Je suis en danger</Text>
        <Text style={s.sosS}>Appel gratuit au 1308 · alerte avec votre position</Text>
        <View style={s.sosBtn}>
          <Ico n="phone" size={18} color={C.red} />
          <Text style={{ color: C.red, fontWeight: '800', fontSize: 15 }}>Demander de l’aide</Text>
        </View>
      </Press>

      <View style={s.hero}>
        <View style={s.heroC} />
        <Image source={MARK} style={s.heroAv} resizeMode="contain" />
        <Text style={s.heroT}>Parler à Tantie</Text>
        <Text style={s.heroS}>Elle vous écoute en privé.</Text>
        <View style={{ flexDirection: 'row', gap: 10, marginTop: 10 }}>
          <Press style={s.mic} onPress={startListen}>
            <Ico n="mic" size={22} color="#FFF6E6" />
          </Press>
          <Press style={s.writeBtn} onPress={() => go('chat')}>
            <Ico n="chat" size={18} color={C.ink} />
            <Text style={{ fontWeight: '800', fontSize: 14 }}>Écrire</Text>
          </Press>
        </View>
      </View>

      <Press style={[s.card, { flexDirection: 'row', alignItems: 'center', gap: 12 }]} onPress={() => go('moi')}>
        <View style={[s.pb, { backgroundColor: contact ? C.greenSoft : C.orangeSoft }]}>
          <Ico n="user" size={22} color={contact ? C.green : C.orange} />
        </View>
        <View style={{ flex: 1 }}>
          <Text style={{ fontWeight: '800', fontSize: 15 }}>
            {contact ? contact.name : 'Personne de confiance'}
          </Text>
          <Text style={s.t}>
            {contact ? 'Sera prévenue avec votre position' : 'À ajouter dans Moi'}
          </Text>
        </View>
        <Ico n="chev" size={18} color={C.muted} />
      </Press>
    </ScrollView>
  );
}

/* ------------------------------ DROITS ----------------------------- */
const DROITS = [
  {
    k: 'mariage', title: 'Le mariage forcé', bg: '#FFE3C0', bd: '#F28A1E',
    icon: require('./assets/icon-alliance.png'),
    sub: 'On ne peut pas vous obliger à épouser quelqu’un. Avant 18 ans, le mariage est interdit.',
    tag: 'Code pénal, art. 439',
    intro: 'Vous seule décidez de vous marier, et jamais avant 18 ans.',
    loi: [
      'Forcer quelqu’un à se marier (civil, coutumier ou religieux) est un délit : 1 à 5 ans de prison.',
      'Les parents ou tuteurs qui autorisent le mariage d’un mineur sont punis de la même façon.',
      'Chaque futur époux doit consentir personnellement. Mariage interdit avant 18 ans.',
    ],
    faire: [
      'Si vous êtes menacée d’un mariage forcé, le juge peut vous donner en urgence une ordonnance de protection.',
      'Votre plainte doit être reçue sans certificat médical.',
      'Vous pouvez être accompagnée d’un avocat.',
    ],
    src: 'Code pénal art. 439 · Loi 2019-570 art. 2, 4, 5 · Loi 2021-894 art. 10 · Procédure pénale art. 786',
  },
  {
    k: 'violences', title: 'Les violences physiques', bg: '#FCE0DB', bd: '#D7352B',
    icon: require('./assets/icon-bouclier.png'),
    sub: 'Coups, gifles, strangulation : c’est puni par la loi, même par un conjoint ou un proche.',
    tag: 'Code pénal, art. 381 et 383',
    intro: 'Personne n’a le droit de vous frapper ou de vous blesser, pas même votre conjoint.',
    loi: [
      'Frapper, blesser ou exercer toute autre violence est puni : de 1 mois à 20 ans de prison selon la gravité.',
      'Si l’auteur est votre conjoint ou concubin, les peines sont plus lourdes.',
      'Les violences morales sont aussi punies.',
    ],
    faire: [
      'Si vous êtes en danger, le juge peut vous donner en urgence une ordonnance de protection.',
      'Vous pouvez porter plainte à la police ou à la gendarmerie : les autorités doivent donner suite.',
      'Votre plainte doit être reçue sans certificat médical.',
    ],
    src: 'Code pénal art. 381, 383, 390-1 · Loi 2021-894 art. 1 et 2 · Procédure pénale art. 786',
  },
  {
    k: 'ressources', title: 'Le déni de ressources', bg: '#DDEFE1', bd: '#1D5E3E',
    icon: require('./assets/icon-interdit.png'),
    sub: 'Empêcher une femme d’hériter, de garder ses revenus ou une fille d’aller à l’école est une violence.',
    tag: 'Loi sur les successions, art. 26',
    intro: 'Votre argent, votre héritage et l’école de vos enfants sont des droits.',
    loi: [
      'La veuve est héritière : elle ne peut plus être écartée de la succession de son mari (un quart pour le conjoint, trois quarts pour les enfants).',
      'Les parents doivent inscrire leurs enfants à l’école dès 6 ans, sinon 2 à 6 mois de prison ou une amende.',
      'Ne pas payer une pension alimentaire fixée par le juge pendant plus de 2 mois est puni.',
    ],
    faire: [
      'Une élève victime de violences ou de déni de ressources peut demander un report de scolarité.',
      'Une fille enceinte ou mère peut aussi en bénéficier.',
      'Les autorités doivent recevoir votre plainte.',
    ],
    src: 'Loi 2019-573 art. 26 · Loi 2015-635 art. 17 · Code pénal art. 453 · Arrêté 254/MENA/DESC (2024)',
  },
];

const dr = StyleSheet.create({
  card: { borderWidth: 1.5, borderRadius: 22, padding: 16, marginBottom: 12, overflow: 'hidden' },
  ring: { position: 'absolute', right: -40, top: -30, width: 140, height: 140, borderRadius: 70, borderWidth: 3, borderColor: '#2B1D14', opacity: 0.1 },
  ring2: { position: 'absolute', right: -10, top: 0, width: 80, height: 80, borderRadius: 40, borderWidth: 3, borderColor: '#2B1D14', opacity: 0.1 },
  ic: { width: 52, height: 52, borderRadius: 26, backgroundColor: '#fff', alignItems: 'center', justifyContent: 'center' },
  icImg: { width: 30, height: 30, tintColor: '#1D5E3E' },
  pill: { alignSelf: 'flex-start', backgroundColor: '#fff', borderRadius: 999, paddingVertical: 4, paddingHorizontal: 10, marginTop: 10 },
  box: { backgroundColor: '#fff', borderRadius: 20, padding: 16, marginBottom: 12 },
});

function Droits({ go }) {
  const [open, setOpen] = useState(null);
  const [speaking, setSpeaking] = useState(false);

  useEffect(() => () => { try { Speech.stop(); } catch (e) {} }, []);

  const toggleSpeak = (d) => {
    if (speaking) { try { Speech.stop(); } catch (e) {} setSpeaking(false); return; }
    const txt = [d.title + '.', d.intro, 'Ce que dit la loi.', ...d.loi, 'Ce que vous pouvez faire.', ...d.faire]
      .join(' ').replace(/1308/g, 'treize zéro huit');
    setSpeaking(true);
    Speech.speak(txt, { language: 'fr-FR', rate: 0.9, onDone: () => setSpeaking(false), onStopped: () => setSpeaking(false), onError: () => setSpeaking(false) });
  };
  const close = () => { try { Speech.stop(); } catch (e) {} setSpeaking(false); setOpen(null); };

  const d = DROITS.find((x) => x.k === open);
  if (d) {
    return (
      <ScrollView style={s.sc} contentContainerStyle={{ paddingBottom: 24 }} showsVerticalScrollIndicator={false}>
        <View style={[dr.card, { backgroundColor: d.bg, borderColor: d.bd, marginTop: 6 }]}>
          <View style={dr.ring} /><View style={dr.ring2} />
          <Press onPress={close} style={{ flexDirection: 'row', alignItems: 'center', gap: 6, minHeight: 44 }} accessibilityLabel="Retour">
            <Ico n="back" size={18} color={C.ink} />
            <Text style={{ fontWeight: '800', fontSize: 15, color: C.ink }}>Mes droits</Text>
          </Press>
          <View style={{ flexDirection: 'row', alignItems: 'center', gap: 12, marginTop: 4 }}>
            <View style={dr.ic}><Image source={d.icon} style={dr.icImg} resizeMode="contain" /></View>
            <Text style={[s.h1, { fontSize: 26, lineHeight: 30, flex: 1, color: C.ink }]}>{d.title}</Text>
          </View>
          <Text style={{ fontSize: 15, lineHeight: 21, color: C.ink, marginTop: 10 }}>{d.intro}</Text>
          <Press style={[s.btn, { marginTop: 14 }]} onPress={() => toggleSpeak(d)}>
            <Ico n="play" size={16} color="#fff" />
            <Text style={s.btnT}>{speaking ? 'Arrêter' : 'Écouter la fiche · 1 min'}</Text>
          </Press>
        </View>

        <View style={dr.box}>
          <Text style={{ fontWeight: '800', fontSize: 17, color: C.ink, marginBottom: 8 }}>Ce que dit la loi</Text>
          {d.loi.map((x, i) => <Text key={i} style={{ fontSize: 15, lineHeight: 21, color: C.ink, marginBottom: 8 }}>•  {x}</Text>)}
        </View>
        <View style={dr.box}>
          <Text style={{ fontWeight: '800', fontSize: 17, color: C.ink, marginBottom: 8 }}>Ce que vous pouvez faire</Text>
          {d.faire.map((x, i) => <Text key={i} style={{ fontSize: 15, lineHeight: 21, color: C.ink, marginBottom: 8 }}>•  {x}</Text>)}
        </View>
        <Text style={[s.t, { marginBottom: 14 }]}>Sources : {d.src}</Text>

        <Press style={[s.btn, s.btnR, { minHeight: 52, marginBottom: 10 }]} onPress={() => Linking.openURL('tel:1308')}>
          <Ico n="phone" size={18} color="#fff" />
          <Text style={s.btnT}>Appeler le 1308</Text>
        </Press>
        <Press style={[s.btn, s.btnO]} onPress={() => { close(); go && go('aide'); }}>
          <Text style={[s.btnT, { color: C.ink }]}>Trouver de l’aide près de moi</Text>
        </Press>
      </ScrollView>
    );
  }

  return (
    <ScrollView style={s.sc} contentContainerStyle={{ paddingBottom: 24 }} showsVerticalScrollIndicator={false}>
      <View style={s.bar}>
        <Text style={[s.h1, { fontSize: 28, lineHeight: 32 }]}>Mes droits</Text>
      </View>
      <Text style={[s.t, { marginTop: 6, marginBottom: 12 }]}>
        Choisissez votre situation. Fiches courtes, en mots simples, d’après les textes de loi ivoiriens.
      </Text>

      {DROITS.map((x) => (
        <View key={x.k} style={[dr.card, { backgroundColor: x.bg, borderColor: x.bd }]}>
          <View style={dr.ring} /><View style={dr.ring2} />
          <View style={{ flexDirection: 'row', alignItems: 'center', gap: 12 }}>
            <View style={dr.ic}><Image source={x.icon} style={dr.icImg} resizeMode="contain" /></View>
            <Text style={{ fontWeight: '800', fontSize: 19, lineHeight: 23, color: C.ink, flex: 1 }}>{x.title}</Text>
          </View>
          <Text style={{ fontSize: 15, lineHeight: 21, color: C.ink, marginTop: 10 }}>{x.sub}</Text>
          <View style={dr.pill}><Text style={{ fontSize: 12, fontWeight: '800', color: C.ink }}>{x.tag}</Text></View>
          <View style={{ flexDirection: 'row', gap: 8, marginTop: 12 }}>
            <Press style={[s.btn, { flex: 1, minHeight: 46 }]} onPress={() => { setOpen(x.k); setTimeout(() => toggleSpeak(x), 0); }}>
              <Ico n="play" size={14} color="#fff" />
              <Text style={[s.btnT, { fontSize: 14 }]}>Écouter · 1 min</Text>
            </Press>
            <Press style={[s.btn, { flex: 1, minHeight: 46, backgroundColor: 'transparent', borderWidth: 1.5, borderColor: C.ink }]} onPress={() => setOpen(x.k)}>
              <Text style={[s.btnT, { color: C.ink, fontSize: 14 }]}>Lire la fiche</Text>
            </Press>
          </View>
        </View>
      ))}
    </ScrollView>
  );
}

/* ------------------------------ AIDE ------------------------------- */
function Aide({ toast }) {
  const [city, setCity] = useState('Abidjan');
  const list =
    city === 'Abidjan'
      ? [
          ['Centre d’écoute pour victimes', 'Cocody · 1,2 km', 'Ouvert maintenant'],
          ['Centre de santé, prise en charge VBG', 'Abobo · certificat gratuit', 'Ouvert 24 h/24'],
          ['Bureau d’aide juridique', 'Plateau · avec rendez-vous', 'Ferme à 17 h'],
        ]
      : [
          ['Centre social de ' + city, 'Centre-ville', 'Ouvert maintenant'],
          ['Hôpital régional de ' + city, 'Service d’accueil des victimes', 'Ouvert 24 h/24'],
          ['Tribunal de ' + city, 'Permanence juridique le mardi', 'Ferme à 16 h'],
        ];

  return (
    <ScrollView style={s.sc} contentContainerStyle={{ paddingBottom: 24 }} showsVerticalScrollIndicator={false}>
      <Text style={[s.h1, { fontSize: 28, lineHeight: 32 }]}>Où aller</Text>
      <Text style={[s.t, { marginTop: 6, marginBottom: 8 }]}>
        Lieux d’écoute et de soins. Gratuit. Vous n’avez rien à prouver.
      </Text>

      <ScrollView horizontal showsHorizontalScrollIndicator={false} style={{ marginVertical: 8 }} contentContainerStyle={{ gap: 8 }}>
        {CITIES.map((n) => (
          <Press key={n} style={[s.chip, city === n && s.chipOn]} onPress={() => setCity(n)}>
            <Text style={{ fontWeight: '800', fontSize: 14, color: city === n ? '#fff' : C.ink }}>{n}</Text>
          </Press>
        ))}
      </ScrollView>

      {list.map(([name, where, open], i) => (
        <View key={i} style={[s.card, { marginBottom: 10 }]}>
          <Text style={{ fontWeight: '800', fontSize: 15 }}>{name}</Text>
          <Text style={s.t}>{where}</Text>
          <View style={{ flexDirection: 'row', gap: 6, marginTop: 8, marginBottom: 10 }}>
            <View style={[s.tag, !open.startsWith('Ferme') && s.tagOk]}>
              <Text style={[s.tagT, !open.startsWith('Ferme') && { color: C.green }]}>{open}</Text>
            </View>
            <View style={s.tag}><Text style={s.tagT}>Gratuit</Text></View>
          </View>
          <View style={{ flexDirection: 'row', gap: 8 }}>
            <Press style={[s.btn, { flex: 1, minHeight: 44 }]} onPress={() => toast('Appel (simulation)')}>
              <Ico n="phone" size={16} color="#fff" />
              <Text style={s.btnT}>Appeler</Text>
            </Press>
            <Press style={[s.btn, s.btnO, { flex: 1, minHeight: 44 }]} onPress={() => toast('Itinéraire (simulation)')}>
              <Text style={[s.btnT, { color: C.ink }]}>Voir le chemin</Text>
            </Press>
          </View>
        </View>
      ))}
    </ScrollView>
  );
}

/* ------------------------------ MOI -------------------------------- */
function Moi({ contact, onSaveContact, onDelContact, toast }) {
  const [name, setName] = useState(contact?.name || '');
  const [phone, setPhone] = useState(contact?.phone || '');

  useEffect(() => {
    setName(contact?.name || '');
    setPhone(contact?.phone || '');
  }, [contact]);

  return (
    <ScrollView style={s.sc} contentContainerStyle={{ paddingBottom: 24 }} showsVerticalScrollIndicator={false}>
      <Text style={[s.h1, { fontSize: 28, lineHeight: 32 }]}>Moi</Text>
      <Text style={[s.t, { marginTop: 6, marginBottom: 12 }]}>
        Votre personne de confiance. Tout reste sur votre téléphone.
      </Text>

      <View style={s.card}>
        <Text style={{ fontWeight: '800', marginBottom: 10, fontSize: 16 }}>Personne de confiance</Text>
        <Text style={[s.t, { marginBottom: 8 }]}>
          En cas de danger, elle reçoit un SMS ou WhatsApp avec votre position. Le message ne mentionne pas Allô Tantie.
        </Text>
        <TextInput
          style={s.field}
          placeholder="Prénom"
          placeholderTextColor={C.muted}
          value={name}
          onChangeText={setName}
        />
        <TextInput
          style={s.field}
          placeholder="Numéro (ex. 07 00 00 00 00)"
          placeholderTextColor={C.muted}
          value={phone}
          onChangeText={setPhone}
          keyboardType="phone-pad"
        />
        <View style={{ flexDirection: 'row', gap: 8 }}>
          <Press
            style={[s.btn, { flex: 1 }]}
            onPress={() => {
              const n = name.trim();
              const p = phone.trim();
              if (!n || p.replace(/\D/g, '').length < 8) {
                toast('Prénom et numéro (8 chiffres au moins)');
                return;
              }
              onSaveContact({ name: n, phone: p });
              toast('Personne de confiance enregistrée');
            }}
          >
            <Text style={s.btnT}>Enregistrer</Text>
          </Press>
          {contact && (
            <Press
              style={[s.btn, s.btnR, { flex: 1 }]}
              onPress={() => {
                onDelContact();
                setName('');
                setPhone('');
                toast('Personne retirée');
              }}
            >
              <Text style={s.btnT}>Retirer</Text>
            </Press>
          )}
        </View>
      </View>

    </ScrollView>
  );
}

/* ---------------------------- PARAMÈTRES --------------------------- */
function Settings({ back, exitKind, setExitKind, changePin, lockNow, lang, openLang, toast }) {
  return (
    <ScrollView style={s.sc} contentContainerStyle={{ paddingBottom: 24 }} showsVerticalScrollIndicator={false}>
      <Press style={[s.sm, { alignSelf: 'flex-start', marginBottom: 8 }]} onPress={back}>
        <Ico n="back" size={18} />
        <Text style={{ fontWeight: '800', fontSize: 13 }}>Retour</Text>
      </Press>
      <Text style={[s.h1, { fontSize: 28, lineHeight: 32 }]}>Paramètres</Text>
      <Text style={[s.t, { marginTop: 6, marginBottom: 12 }]}>
        Sortie rapide, sécurité et langue. Tout reste sur votre téléphone.
      </Text>

      <View style={s.card}>
        <Text style={{ fontWeight: '800', marginBottom: 6, fontSize: 16 }}>Sortie rapide</Text>
        <Text style={[s.t, { marginBottom: 10 }]}>
          L’icône de sortie, en haut de chaque écran, affiche une fausse appli. Il n’y a aucun moyen d’en revenir directement : en la quittant, vous sortez de l’app, et le code est redemandé à la réouverture. Choisissez la fausse appli :
        </Text>
        {EXIT_KINDS.map(([k, label]) => (
          <Press
            key={k}
            style={[s.opt, exitKind === k && s.optOn]}
            onPress={() => {
              setExitKind(k);
              toast('Sortie rapide : ' + label);
            }}
          >
            <Text style={{ fontWeight: '800', fontSize: 15 }}>{label}</Text>
            {exitKind === k && <Text style={{ color: C.green, fontWeight: '800' }}>✓</Text>}
          </Press>
        ))}
      </View>

      <View style={[s.card, { marginTop: 12 }]}>
        <Text style={{ fontWeight: '800', marginBottom: 10, fontSize: 16 }}>Sécurité</Text>
        <Press style={[s.btn, s.btnO, { marginBottom: 8 }]} onPress={changePin}>
          <Ico n="lock" size={16} />
          <Text style={[s.btnT, { color: C.ink }]}>Changer mon code</Text>
        </Press>
        <Press style={[s.btn, s.btnO]} onPress={lockNow}>
          <Text style={[s.btnT, { color: C.ink }]}>Verrouiller maintenant</Text>
        </Press>
      </View>

      <View style={[s.card, { marginTop: 12 }]}>
        <Text style={{ fontWeight: '800', marginBottom: 10, fontSize: 16 }}>Langue</Text>
        <Press style={[s.btn, s.btnO]} onPress={openLang}>
          <Text style={[s.btnT, { color: C.ink }]}>{lang[1]}</Text>
          <Ico n="chev" size={14} color={C.muted} />
        </Press>
      </View>
    </ScrollView>
  );
}

/* ------------------------------ CHAT ------------------------------- */
function VoiceBubble({ uri, sec }) {
  const player = useAudioPlayer(uri || null);
  const status = useAudioPlayerStatus(player);
  const playing = !!(status && status.playing);
  const onPlay = async () => {
    if (!uri || !player) return;
    try {
      if (playing) {
        player.pause();
      } else {
        const dur = status && status.duration ? status.duration : 0;
        const cur = status && status.currentTime ? status.currentTime : 0;
        if (dur > 0 && cur >= dur - 0.2) await player.seekTo(0);
        player.play();
      }
    } catch (e) {}
  };
  return (
    <Press onPress={onPlay} style={{ flexDirection: 'row', alignItems: 'center', gap: 10, minWidth: 170 }}>
      <View style={{ width: 32, height: 32, borderRadius: 16, backgroundColor: '#fff', alignItems: 'center', justifyContent: 'center' }}>
        <Ico n={playing ? 'x' : 'play'} size={14} color={C.green} />
      </View>
      <View style={{ flex: 1, height: 4, borderRadius: 2, backgroundColor: 'rgba(255,255,255,0.35)' }} />
      <Text style={{ color: '#fff', fontWeight: '700' }}>0:{String(Math.max(1, sec || 1)).padStart(2, '0')}</Text>
    </Press>
  );
}

function Chat({ voiceStart, lang, back, openAlert, go, toast }) {
  const [msgs, setMsgs] = useState([]);
  const [input, setInput] = useState('');
  const [auto, setAuto] = useState(!!voiceStart);
  const [recording, setRecording] = useState(false);
  const [recSec, setRecSec] = useState(0);
  const scrollRef = useRef(null);
  const recTimer = useRef(null);
  const history = useRef([]);
  const startedRef = useRef(false);

  const recorder = useAudioRecorder(RecordingPresets.HIGH_QUALITY);
  const recState = useAudioRecorderState(recorder);

  useEffect(() => {
    const hello =
      (lang[0] === 'di' ? '« I ni sɔgɔma, ne ye Tantie ye. » ' : '') +
      'Bonjour, je suis Tantie. Vous pouvez m’écrire ou me parler. Ce que vous dites reste entre nous.';
    setMsgs([{ role: 'her', text: hello }]);
    if (voiceStart && !startedRef.current) {
      startedRef.current = true;
      setTimeout(() => { startRec(); }, 400);
    }
    return () => {
      try { Speech.stop(); } catch (e) {}
      clearInterval(recTimer.current);
      try { if (recorder.isRecording) recorder.stop(); } catch (e) {}
    };
  }, []);

  const speak = (t) => {
    try {
      Speech.stop();
      const clean = t
        .replace(/«[^»]*»/g, '')
        .replace(/1308/g, 'treize zéro huit')
        .replace(/n°/g, 'numéro');
      Speech.speak(clean, { language: 'fr-FR', rate: 0.9 });
    } catch (e) {}
  };

  const add = (role, text, extra) => {
    setMsgs((m) => {
      const next = [...m, { role, text, extra }];
      setTimeout(() => scrollRef.current?.scrollToEnd({ animated: true }), 80);
      return next;
    });
    if (role === 'her' && auto && text) speak(text);
  };

  const answer = async (txt) => {
    history.current.push({ role: 'user', content: txt });
    const typingId = Date.now();
    setMsgs((m) => [...m, { role: 'her', text: '', typing: true, id: typingId }]);
    setTimeout(() => scrollRef.current?.scrollToEnd({ animated: true }), 50);

    let reply = localReply(txt);
    const base = serverUrl();
    if (base) {
      try {
        const r = await fetch(base + '/chat', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ messages: history.current }),
        });
        const j = await r.json();
        if (r.ok && j.reply) reply = { text: j.reply, source: null };
      } catch (e) {}
    }

    history.current.push({ role: 'assistant', content: reply.text });
    setMsgs((m) => {
      const without = m.filter((x) => x.id !== typingId);
      return [...without, { role: 'her', text: reply.text, source: reply.source }];
    });
    if (auto) speak(reply.text);
    setTimeout(() => scrollRef.current?.scrollToEnd({ animated: true }), 80);
  };

  const sendText = () => {
    const v = input.trim();
    if (!v) return;
    setInput('');
    add('me', v);
    answer(v);
  };

  const startRec = async () => {
    try {
      guard.busy = true;
      const p = await requestRecordingPermissionsAsync();
      if (!p.granted) {
        guard.busy = false;
        toast && toast('Autorisez le micro pour enregistrer votre voix');
        return;
      }
      await setAudioModeAsync({ allowsRecording: true, playsInSilentMode: true });
      await recorder.prepareToRecordAsync();
      recorder.record();
      setRecording(true);
      setRecSec(0);
      clearInterval(recTimer.current);
      recTimer.current = setInterval(() => setRecSec((s) => s + 1), 1000);
      guard.busy = false;
    } catch (e) {
      guard.busy = false;
      setRecording(false);
      toast && toast('Enregistrement indisponible sur cet appareil');
    }
  };

  const cancelRec = async () => {
    clearInterval(recTimer.current);
    setRecording(false);
    try { await recorder.stop(); } catch (e) {}
  };

  const sendRec = async () => {
    const sec = Math.max(recSec, 1);
    clearInterval(recTimer.current);
    setRecording(false);
    let uri = null;
    try {
      await recorder.stop();
      uri = recorder.uri || (recState && recState.url) || null;
    } catch (e) {}
    try {
      await setAudioModeAsync({ allowsRecording: false, playsInSilentMode: true });
    } catch (e) {}
    add('me', '', { voice: sec, uri });
    setMsgs((m) => [...m, { role: 'her', text: '', typing: true, id: 'v' }]);
    setTimeout(() => {
      setMsgs((m) => {
        const without = m.filter((x) => x.id !== 'v');
        return [
          ...without,
          {
            role: 'her',
            text: 'J’ai bien reçu votre message vocal. Vous pouvez le réécouter en touchant le message. Pour l’instant je ne comprends pas encore la voix : écrivez-moi en quelques mots, ou appelez le 1308, jour et nuit.',
          },
        ];
      });
      if (auto) {
        speak('J’ai bien reçu votre message vocal. Écrivez-moi en quelques mots, ou appelez le 1308.');
      }
    }, 900);
  };

  return (
    <KeyboardAvoidingView style={{ flex: 1 }} behavior={Platform.OS === 'ios' ? 'padding' : undefined}>
      <View style={[s.bar, { paddingHorizontal: 16, paddingTop: 4, paddingBottom: 6 }]}>
        <Press style={s.sm} onPress={back}>
          <Ico n="back" size={18} />
          <Text style={{ fontWeight: '800', fontSize: 13 }}>Retour</Text>
        </Press>
        <View style={{ flexDirection: 'row', alignItems: 'center', gap: 8, flex: 1, marginLeft: 8 }}>
          <Image source={LOGO} style={{ width: 36, height: 36, borderRadius: 18 }} />
          <View>
            <Text style={{ fontWeight: '800', fontSize: 16 }}>Tantie</Text>
            <Text style={s.t}>répond en français</Text>
          </View>
        </View>
      </View>

      <Press
        style={{ alignSelf: 'center', marginTop: 6, marginBottom: 4, ...s.sm }}
        onPress={() => {
          setAuto((a) => {
            if (a) try { Speech.stop(); } catch (e) {}
            return !a;
          });
        }}
      >
        <Text style={{ fontWeight: '700', fontSize: 13, color: C.muted }}>
          Lecture à voix haute : {auto ? 'oui' : 'non'}
        </Text>
      </Press>

      <ScrollView
        ref={scrollRef}
        style={{ flex: 1 }}
        contentContainerStyle={{ padding: 16, paddingBottom: 12, gap: 12 }}
        onContentSizeChange={() => scrollRef.current?.scrollToEnd({ animated: true })}
      >
        {msgs.map((m, i) => (
          <View key={i} style={[s.bubble, m.role === 'me' ? s.bubbleMe : s.bubbleHer]}>
            {m.typing ? (
              <Text style={{ color: C.muted }}>…</Text>
            ) : m.extra?.voice ? (
              <VoiceBubble uri={m.extra.uri} sec={m.extra.voice} />
            ) : (
              <Text style={{ fontSize: 15, lineHeight: 22, color: m.role === 'me' ? '#fff' : C.ink }}>{m.text}</Text>
            )}
            {m.role === 'her' && m.text && !m.typing && (
              <Press style={s.say} onPress={() => speak(m.text)}>
                <View style={s.sayI}><Ico n="play" size={12} color="#fff" /></View>
                <Text style={{ fontWeight: '700', fontSize: 13 }}>Écouter</Text>
              </Press>
            )}
            {m.source && (
              <View style={s.src}>
                <Ico n="check" size={12} color={C.green} />
                <Text style={{ color: C.green, fontWeight: '800', fontSize: 12 }}>{m.source}</Text>
              </View>
            )}
          </View>
        ))}
        <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 8, marginTop: 4 }}>
          <Press style={s.chip} onPress={() => go('aide')}><Text style={{ fontWeight: '800', fontSize: 13 }}>Où aller ?</Text></Press>
          <Press style={s.chip} onPress={() => go('droits')}><Text style={{ fontWeight: '800', fontSize: 13 }}>Mes droits</Text></Press>
          <Press style={[s.chip, { backgroundColor: C.red, borderColor: C.red }]} onPress={openAlert}>
            <Text style={{ fontWeight: '800', fontSize: 13, color: '#fff' }}>Parler à une conseillère</Text>
          </Press>
        </View>
      </ScrollView>

      <View style={s.comp}>
        {recording ? (
          <>
            <View style={s.recDot} />
            <Text style={{ flex: 1, fontWeight: '700' }}>
              Je vous écoute · {Math.floor(recSec / 60)}:{String(recSec % 60).padStart(2, '0')}
            </Text>
            <Press style={[s.sm, { borderWidth: 0, backgroundColor: 'transparent' }]} onPress={cancelRec}>
              <Text style={{ fontWeight: '700', color: C.muted }}>Annuler</Text>
            </Press>
            <Press style={s.go} onPress={sendRec}>
              <Ico n="send" size={18} color={C.ink} />
            </Press>
          </>
        ) : (
          <>
            <TextInput
              style={s.compIn}
              placeholder="Écrire à Tantie…"
              placeholderTextColor={C.muted}
              value={input}
              onChangeText={setInput}
              onSubmitEditing={sendText}
              returnKeyType="send"
            />
            <Press style={s.go} onPress={input.trim() ? sendText : startRec}>
              <Ico n={input.trim() ? 'send' : 'mic'} size={20} color={C.ink} />
            </Press>
          </>
        )}
      </View>
    </KeyboardAvoidingView>
  );
}

/* ------------------------------ ALERT ------------------------------ */
function AlertScreen({ contact, back, toast }) {
  const [posLabel, setPosLabel] = useState('Position : activation…');
  const [coords, setCoords] = useState(null);
  const [locStatus, setLocStatus] = useState('idle'); // idle | tracking | denied | error
  const [sheet, setSheet] = useState(false);
  const [msg, setMsg] = useState('');
  const [smsUrl, setSmsUrl] = useState('');
  const [waUrl, setWaUrl] = useState('');
  const watchRef = useRef(null);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        guard.busy = true;
        const p = await Location.requestForegroundPermissionsAsync();
        guard.busy = false;
        if (cancelled) return;
        if (!p.granted) {
          setLocStatus('denied');
          setPosLabel('Position refusée — activez la localisation dans les réglages');
          return;
        }
        setLocStatus('tracking');
        setPosLabel('Position en direct…');
        // Première lecture rapide
        try {
          const pos = await Location.getCurrentPositionAsync({
            accuracy: Location.Accuracy.High,
            maximumAge: 5000,
          });
          if (!cancelled && pos?.coords) {
            setCoords(pos.coords);
            setPosLabel(
              'En direct · ' +
                pos.coords.latitude.toFixed(5) +
                ', ' +
                pos.coords.longitude.toFixed(5) +
                (pos.coords.accuracy ? ' · ±' + Math.round(pos.coords.accuracy) + ' m' : '')
            );
          }
        } catch (e) {}
        // Suivi en temps réel tant que l’écran d’alerte est ouvert
        watchRef.current = await Location.watchPositionAsync(
          {
            accuracy: Location.Accuracy.High,
            timeInterval: 2000,
            distanceInterval: 5,
          },
          (pos) => {
            if (cancelled || !pos?.coords) return;
            setCoords(pos.coords);
            setPosLabel(
              'En direct · ' +
                pos.coords.latitude.toFixed(5) +
                ', ' +
                pos.coords.longitude.toFixed(5) +
                (pos.coords.accuracy ? ' · ±' + Math.round(pos.coords.accuracy) + ' m' : '')
            );
          }
        );
      } catch (e) {
        guard.busy = false;
        if (!cancelled) {
          setLocStatus('error');
          setPosLabel('Position indisponible sur cet appareil');
        }
      }
    })();
    return () => {
      cancelled = true;
      try {
        if (watchRef.current && watchRef.current.remove) watchRef.current.remove();
      } catch (e) {}
      watchRef.current = null;
    };
  }, []);

  const waPhone = (p) => {
    const d = p.replace(/[^\d]/g, '');
    if (p.trim().startsWith('+')) return d;
    if (d.startsWith('00')) return d.slice(2);
    if (d.startsWith('225') && d.length > 10) return d;
    return '225' + d;
  };

  const buildMsg = (c) => {
    const loc = c
      ? 'Ma position en direct : https://maps.google.com/?q=' + c.latitude.toFixed(6) + ',' + c.longitude.toFixed(6) + ' '
      : 'Je n’ai pas pu envoyer ma position. ';
    return (
      'URGENCE : j’ai besoin d’aide, je ne suis pas en sécurité. ' +
      loc +
      'Appelle-moi tout de suite ou préviens la police.'
    );
  };

  const alertTo = async () => {
    if (!contact) {
      toast('Ajoutez d’abord une personne de confiance');
      back();
      return;
    }
    let c = coords;
    // Rafraîchir une dernière fois si possible
    if (!c) {
      try {
        guard.busy = true;
        const p = await Location.requestForegroundPermissionsAsync();
        if (p.granted) {
          const pos = await Location.getCurrentPositionAsync({ accuracy: Location.Accuracy.High });
          c = pos?.coords || null;
          if (c) setCoords(c);
        }
      } catch (e) {
      } finally {
        guard.busy = false;
      }
    }
    const m = buildMsg(c);
    setMsg(m);
    setSmsUrl('sms:' + contact.phone + (Platform.OS === 'ios' ? '&' : '?') + 'body=' + encodeURIComponent(m));
    setWaUrl('https://wa.me/' + waPhone(contact.phone) + '?text=' + encodeURIComponent(m));
    setSheet(true);
  };

  return (
    <ScrollView style={s.sc} contentContainerStyle={{ paddingBottom: 40 }} showsVerticalScrollIndicator={false}>
      <Press style={[s.sm, { alignSelf: 'flex-start', borderWidth: 0, backgroundColor: 'transparent', paddingHorizontal: 0 }]} onPress={back}>
        <Ico n="back" size={18} />
        <Text style={{ fontWeight: '800' }}>Je suis en sécurité</Text>
      </Press>

      <View style={{ flexDirection: 'row', alignItems: 'center', gap: 14, marginTop: 12, marginBottom: 8 }}>
        <View style={s.ring}>
          <Ico n="shield" size={28} color="#fff" />
        </View>
        <Text style={[s.h1, { fontSize: 28, lineHeight: 32, color: C.ink }]}>
          Vous êtes{'\n'}en danger ?
        </Text>
      </View>
      <Text style={{ fontSize: 16, lineHeight: 23, marginBottom: 14 }}>
        Choisissez ce qui vous aide. Vous n’avez rien à écrire.
      </Text>

      <Press
        style={[s.btn, s.btnR, { height: 88, borderRadius: 28, justifyContent: 'flex-start', paddingHorizontal: 20, gap: 14 }]}
        onPress={() => Linking.openURL('tel:1308')}
      >
        <Ico n="phone" size={30} color="#fff" />
        <View>
          <Text style={{ color: '#fff', fontSize: 20, fontWeight: '800' }}>Appeler le 1308</Text>
          <Text style={{ color: '#fff', fontSize: 13, fontWeight: '600', opacity: 0.9 }}>Gratuit · jour et nuit</Text>
        </View>
      </Press>

      <View style={[s.card, { marginTop: 14, borderRadius: 28, padding: 16 }]}>
        <View style={{ flexDirection: 'row', alignItems: 'center', gap: 12, marginBottom: 12 }}>
          <View style={[s.pb, { backgroundColor: C.greenSoft, width: 48, height: 48 }]}>
            <Ico n="user" size={22} color={C.green} />
          </View>
          <View style={{ flex: 1 }}>
            <Text style={{ fontWeight: '800', fontSize: 16 }}>
              {contact ? 'Prévenir ' + contact.name : 'Prévenir ma personne de confiance'}
            </Text>
            <Text style={s.t}>Elle reçoit votre position</Text>
          </View>
        </View>
        <View style={{ flexDirection: 'row', gap: 10 }}>
          <Press style={[s.btn, { flex: 1 }]} onPress={alertTo}>
            <Ico n="chat" size={16} color="#fff" />
            <Text style={s.btnT}>SMS</Text>
          </Press>
          <Press style={[s.btn, s.btnW, { flex: 1 }]} onPress={alertTo}>
            <Ico n="wa" size={16} color="#fff" />
            <Text style={s.btnT}>WhatsApp</Text>
          </Press>
        </View>
        <View style={{ flexDirection: 'row', alignItems: 'center', gap: 10, backgroundColor: C.greenSoft, borderRadius: 16, padding: 10, marginTop: 12 }}>
          <Ico n="pin" size={18} color={C.green} />
          <View style={{ flex: 1 }}>
            <Text style={{ fontSize: 13, lineHeight: 18, fontWeight: '700' }}>{posLabel}</Text>
            <Text style={{ fontSize: 12, color: C.muted, fontWeight: '600', marginTop: 2 }}>
              {locStatus === 'tracking'
                ? 'Mise à jour en direct · jamais stockée sur un serveur'
                : locStatus === 'denied'
                ? 'Sans GPS, le message part sans lien de carte'
                : 'Utilisée uniquement pour l’alerte, jamais gardée'}
            </Text>
          </View>
        </View>
      </View>

      <Text style={[s.t, { marginTop: 12, lineHeight: 18 }]}>
        Le message ne cite pas Allô Tantie. Il reste dans votre téléphone : vous pouvez l’effacer.
      </Text>

      <Modal visible={sheet} transparent animationType="slide" onRequestClose={() => setSheet(false)}>
        <Pressable style={s.scrim} onPress={() => setSheet(false)}>
          <View style={s.sheet} onStartShouldSetResponder={() => true}>
            <View style={s.grab} />
            <Text style={s.sheetH}>Message prêt</Text>
            <Text style={{ backgroundColor: C.bg, borderRadius: 16, padding: 12, fontSize: 14.5, lineHeight: 21, marginBottom: 12 }}>
              {msg}
            </Text>
            <View style={{ flexDirection: 'row', gap: 10 }}>
              <Press style={[s.btn, { flex: 1 }]} onPress={() => Linking.openURL(smsUrl)}>
                <Text style={s.btnT}>Ouvrir le SMS</Text>
              </Press>
              <Press style={[s.btn, s.btnW, { flex: 1 }]} onPress={() => Linking.openURL(waUrl)}>
                <Text style={s.btnT}>Ouvrir WhatsApp</Text>
              </Press>
            </View>
            <Press style={[s.btn, s.btnO, { marginTop: 10 }]} onPress={() => setSheet(false)}>
              <Text style={[s.btnT, { color: C.ink }]}>Fermer</Text>
            </Press>
          </View>
        </Pressable>
      </Modal>
    </ScrollView>
  );
}

/* --------------------------- SORTIE + SOS -------------------------- */
function ExitBtn({ onPress, inline }) {
  return (
    <Press style={[s.exitBtn, !inline && s.exitAbs]} onPress={onPress} accessibilityRole="button" accessibilityLabel="Sortie">
      <Ico n="signout" size={18} color={C.muted} />
    </Press>
  );
}

/* Bandeau fixe : le contenu défile dessous, jamais derrière les icônes */
function ExitBar({ onPress, onSettings }) {
  return (
    <View style={s.exitBar}>
      <Press style={s.exitBtn} onPress={onSettings} accessibilityRole="button" accessibilityLabel="Paramètres">
        <Ico n="settings" size={18} color={C.muted} />
      </Press>
      <ExitBtn inline onPress={onPress} />
    </View>
  );
}

/* Bouton d'urgence : popup flottant. On peut le déplacer (il s'aimante au bord gauche ou droit). */
const sosMem = { x: null, y: null };
const SOS = 60;
function SosPopup({ onPress, pageKey, bottom }) {
  const { width: W, height: H } = useWindowDimensions();
  const minY = TOP + 56;
  const maxY = H - bottom - SOS;
  const startX = sosMem.x == null ? W - SOS - 12 : sosMem.x;
  const startY = Math.min(maxY, Math.max(minY, sosMem.y == null ? maxY : sosMem.y));
  const pos = useRef(new Animated.ValueXY({ x: startX, y: startY })).current;
  const cur = useRef({ x: startX, y: startY });
  const from = useRef({ x: startX, y: startY });
  const live = useRef({});
  live.current = { onPress, W, minY, maxY };
  const sc = useRef(new Animated.Value(0.5)).current;
  const op = useRef(new Animated.Value(0)).current;

  useEffect(() => {
    sc.setValue(0.5);
    op.setValue(0);
    Animated.parallel([
      Animated.spring(sc, { toValue: 1, friction: 5, tension: 120, useNativeDriver: true }),
      Animated.timing(op, { toValue: 1, duration: 180, useNativeDriver: true }),
    ]).start();
  }, [pageKey]);

  const pan = useRef(
    PanResponder.create({
      onStartShouldSetPanResponder: () => true,
      onPanResponderGrant: () => { from.current = { ...cur.current }; },
      onPanResponderMove: (_, g) => {
        const L = live.current;
        const x = Math.min(L.W - SOS - 4, Math.max(4, from.current.x + g.dx));
        const y = Math.min(L.maxY, Math.max(L.minY, from.current.y + g.dy));
        cur.current = { x, y };
        pos.setValue({ x, y });
      },
      onPanResponderRelease: (_, g) => {
        const L = live.current;
        if (Math.abs(g.dx) < 8 && Math.abs(g.dy) < 8) {
          L.onPress();
          return;
        }
        const toX = cur.current.x + SOS / 2 < L.W / 2 ? 12 : L.W - SOS - 12;
        cur.current = { x: toX, y: cur.current.y };
        sosMem.x = toX;
        sosMem.y = cur.current.y;
        Animated.spring(pos.x, { toValue: toX, friction: 7, useNativeDriver: false }).start();
      },
    })
  ).current;

  return (
    <Animated.View
      {...pan.panHandlers}
      accessibilityRole="button"
      accessibilityLabel="Je suis en danger"
      style={[s.sosPop, { transform: pos.getTranslateTransform() }]}
    >
      <Animated.View style={[s.sosPopIn, { opacity: op, transform: [{ scale: sc }] }]}>
        <Ico n="shield" size={22} color="#fff" />
        <Text style={{ color: '#fff', fontWeight: '800', fontSize: 12, marginTop: 1 }}>SOS</Text>
      </Animated.View>
    </Animated.View>
  );
}

/* ------------------------------ APP ROOT --------------------------- */
export default function App() {
  const [screen, setScreen] = useState('home');
  const [sheet, setSheet] = useState(null);
  const [lang, setLang] = useState(LANGS[0]);
  const [pin, setPin] = useState(undefined);
  const [locked, setLocked] = useState(true);
  const [changing, setChanging] = useState(false);
  const [voiceStart, setVoiceStart] = useState(false);
  const [chatKey, setChatKey] = useState(0);
  const [contact, setContact] = useState(null);
  const [exitKind, setExitKind] = useState('meteo');
  const [toastMsg, setToastMsg] = useState('');
  const prevRef = useRef('home');
  const toastTimer = useRef(null);
  const [fontsLoaded] = useFonts({ PlayfairDisplay_700Bold });

  useEffect(() => {
    SecureStore.getItemAsync(PIN_KEY).then((v) => setPin(v || '')).catch(() => setPin(''));
    SecureStore.getItemAsync(CONTACT_KEY)
      .then((v) => { if (v) setContact(JSON.parse(v)); })
      .catch(() => {});
    SecureStore.getItemAsync(EXIT_KEY)
      .then((v) => { if (v && EXIT_KINDS.some(([k]) => k === v)) setExitKind(v); })
      .catch(() => {});

    const sub = AppState.addEventListener('change', (st) => {
      if (st !== 'active' && !guard.busy) {
        setLocked(true);
        setChanging(false);
        setSheet(null);
        setScreen('home');
      }
    });
    return () => sub.remove();
  }, []);

  // Sur la fausse appli : retour Android = fermer l'app, code redemandé ensuite
  useEffect(() => {
    if (screen !== 'decoy') return undefined;
    const sub = BackHandler.addEventListener('hardwareBackPress', () => {
      setLocked(true);
      setScreen('home');
      BackHandler.exitApp();
      return true;
    });
    return () => sub.remove();
  }, [screen]);

  const toast = useCallback((m) => {
    setToastMsg(m);
    clearTimeout(toastTimer.current);
    toastTimer.current = setTimeout(() => setToastMsg(''), 2400);
  }, []);

  const savePin = (v) => {
    setPin(v);
    SecureStore.setItemAsync(PIN_KEY, v).catch(() => {});
  };

  const saveContact = (c) => {
    setContact(c);
    SecureStore.setItemAsync(CONTACT_KEY, JSON.stringify(c)).catch(() => {});
  };

  const delContact = () => {
    setContact(null);
    SecureStore.deleteItemAsync(CONTACT_KEY).catch(() => {});
  };

  const saveExit = (k) => {
    setExitKind(k);
    SecureStore.setItemAsync(EXIT_KEY, k).catch(() => {});
  };

  const go = (to, o = {}) => {
    setSheet(null);
    if (to === 'chat') {
      setVoiceStart(!!o.voice);
      setChatKey((k) => k + 1);
    }
    setScreen(to);
  };

  const openSettings = () => {
    if (screen !== 'settings') prevRef.current = screen;
    go('settings');
  };
  const closeSettings = () => {
    const p = prevRef.current;
    go(['chat', 'alert', 'settings'].includes(p) ? 'home' : p);
  };

  // Sortie : fausse appli, sans retour direct vers l'app (quitter cette page = sortir de l'app)
  const quit = () => {
    setSheet(null);
    setChanging(false);
    setScreen('decoy');
  };

  if (pin === undefined || !fontsLoaded) {
    return <View style={{ flex: 1, backgroundColor: C.bg }} />;
  }

  if (screen === 'decoy') {
    return (
      <Decoy kind={exitKind} />
    );
  }

  if (changing) {
    return (
      <View style={{ flex: 1, backgroundColor: C.bg }}>
        <Lock
          mode="change"
          saved={pin}
          onDone={(v) => { savePin(v); setChanging(false); toast('Code mis à jour'); }}
          onCancel={() => setChanging(false)}
        />
        <ExitBtn onPress={quit} />
      </View>
    );
  }

  if (locked) {
    return (
      <View style={{ flex: 1, backgroundColor: C.bg }}>
        <Lock
          mode={pin ? 'enter' : 'setup'}
          saved={pin}
          onDone={(v) => {
            if (!pin) savePin(v);
            setLocked(false);
          }}
        />
        <ExitBtn onPress={quit} />
      </View>
    );
  }

  const showNav = ['home', 'droits', 'aide', 'moi'].includes(screen);
  const showSos = ['droits', 'aide', 'moi', 'chat', 'settings'].includes(screen);
  const tabs = [
    ['home', 'Accueil', 'home'],
    ['droits', 'Droits', 'book'],
    ['aide', 'Aide', 'pin'],
    ['moi', 'Moi', 'user'],
  ];

  return (
    <View style={{ flex: 1, backgroundColor: C.bg }}>
      <StatusBar barStyle="dark-content" backgroundColor={C.bg} />

      <ExitBar onPress={quit} onSettings={openSettings} />

      <View style={{ flex: 1 }}>
      {screen === 'home' && (
        <Home
          go={go}
          lang={lang}
          openLang={() => setSheet('lang')}
          startListen={() => go('chat', { voice: true })}
          contact={contact}
        />
      )}
      {screen === 'droits' && <Droits go={go} />}
      {screen === 'aide' && <Aide toast={toast} />}
      {screen === 'moi' && (
        <Moi
          contact={contact}
          onSaveContact={saveContact}
          onDelContact={delContact}
          toast={toast}
        />
      )}
      {screen === 'settings' && (
        <Settings
          back={closeSettings}
          exitKind={exitKind}
          setExitKind={saveExit}
          changePin={() => setChanging(true)}
          lockNow={() => setLocked(true)}
          lang={lang}
          openLang={() => setSheet('lang')}
          toast={toast}
        />
      )}
      {screen === 'chat' && (
        <Chat
          key={chatKey}
          voiceStart={voiceStart}
          lang={lang}
          back={() => go('home')}
          openAlert={() => go('alert')}
          go={go}
          toast={toast}
        />
      )}
      {screen === 'alert' && (
        <AlertScreen contact={contact} back={() => go('home')} toast={toast} />
      )}
      </View>

      {showNav && (
        <View style={s.nav}>
          {tabs.map(([k, n, e]) => (
            <Press
              key={k}
              style={[s.tabB, screen === k && s.tabOn]}
              onPress={() => go(k)}
            >
              <Ico n={e} size={20} color={screen === k ? '#fff' : C.muted} />
              <Text style={{ fontSize: 11.5, fontWeight: '700', color: screen === k ? '#fff' : C.muted }}>{n}</Text>
            </Press>
          ))}
        </View>
      )}

      {showSos && <SosPopup onPress={() => go('alert')} pageKey={screen} bottom={showNav ? 96 : 92} />}

      {/* Langue */}
      <Modal visible={sheet === 'lang'} transparent animationType="slide" onRequestClose={() => setSheet(null)}>
        <Pressable style={s.scrim} onPress={() => setSheet(null)}>
          <View style={s.sheet} onStartShouldSetResponder={() => true}>
            <View style={s.grab} />
            <Text style={s.sheetH}>Dans quelle langue ?</Text>
            <Text style={[s.t, { marginBottom: 12 }]}>
              Tantie répond en français. Dioula et baoulé arrivent bientôt.
            </Text>
            {LANGS.map((L) => (
              <Press
                key={L[0]}
                style={[s.opt, lang[0] === L[0] && s.optOn]}
                onPress={() => setLang(L)}
              >
                <View>
                  <Text style={{ fontWeight: '800', fontSize: 15 }}>{L[1]}</Text>
                  <Text style={s.t}>{lang[0] === L[0] ? 'Sélectionnée ✓' : L[2]}</Text>
                </View>
              </Press>
            ))}
            <Press style={[s.btn, { marginTop: 8 }]} onPress={() => setSheet(null)}>
              <Text style={s.btnT}>Continuer</Text>
            </Press>
          </View>
        </Pressable>
      </Modal>

      {!!toastMsg && (
        <View style={s.toast}>
          <Text style={{ color: '#fff', fontWeight: '700', fontSize: 13.5, textAlign: 'center' }}>{toastMsg}</Text>
        </View>
      )}
    </View>
  );
}

/* ------------------------------ STYLES ----------------------------- */
const s = StyleSheet.create({
  sc: { flex: 1, backgroundColor: C.bg, paddingHorizontal: 20, paddingTop: 4 },
  bar: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', minHeight: 44 },
  sm: {
    minHeight: 40, paddingHorizontal: 14, borderRadius: 99, flexDirection: 'row', alignItems: 'center', gap: 6,
    backgroundColor: C.card, borderWidth: 1.5, borderColor: C.line,
  },
  exit: { backgroundColor: C.orangeSoft, borderColor: 'transparent' },
  t: { fontSize: 13, color: C.muted, fontWeight: '600' },
  h1: { fontFamily: SERIF, fontSize: 32, lineHeight: 36, color: C.green, marginTop: 2 },

  hero: {
    minHeight: 128, borderRadius: 32, backgroundColor: C.orange, padding: 16, paddingLeft: 20, marginVertical: 12, overflow: 'hidden',
  },
  heroC: { position: 'absolute', right: -30, top: -40, width: 150, height: 150, borderRadius: 75, backgroundColor: '#FFB45A' },
  heroAv: { position: 'absolute', right: 10, top: 10, width: 84, height: 84 / MARK_RATIO },
  heroT: { fontFamily: SERIF, fontSize: 21, color: C.ink },
  heroS: { fontSize: 13, color: C.ink, opacity: 0.85, marginTop: 2, lineHeight: 18, maxWidth: '62%' },
  mic: {
    width: 46, height: 46, borderRadius: 23, backgroundColor: C.ink, alignItems: 'center', justifyContent: 'center',
  },
  writeBtn: {
    flexDirection: 'row', alignItems: 'center', gap: 8, backgroundColor: '#FFF6E6',
    borderRadius: 99, paddingHorizontal: 16, height: 40,
  },

  row: { flexDirection: 'row', gap: 12 },
  tile: {
    flex: 1, height: 112, borderRadius: 28, padding: 16, justifyContent: 'space-between',
  },
  tileB: { fontWeight: '800', fontSize: 16 },
  tileS: { fontSize: 13, fontWeight: '600', opacity: 0.85, marginTop: 2 },

  card: { backgroundColor: C.card, borderWidth: 1.5, borderColor: C.line, borderRadius: 24, padding: 14 },
  pb: { width: 44, height: 44, borderRadius: 22, backgroundColor: C.orangeSoft, alignItems: 'center', justifyContent: 'center' },

  chip: {
    minHeight: 40, paddingHorizontal: 16, borderRadius: 99, backgroundColor: C.card,
    borderWidth: 1.5, borderColor: C.line, alignItems: 'center', justifyContent: 'center',
  },
  chipOn: { backgroundColor: C.green, borderColor: C.green },

  fc: {
    flexDirection: 'row', alignItems: 'center', gap: 12, backgroundColor: C.card,
    borderWidth: 1.5, borderColor: C.line, borderRadius: 22, padding: 14, marginBottom: 10,
  },

  tag: { backgroundColor: C.bg, borderRadius: 8, paddingVertical: 3, paddingHorizontal: 9 },
  tagOk: { backgroundColor: C.greenSoft },
  tagT: { fontSize: 12, fontWeight: '800', color: C.muted },

  btn: {
    minHeight: 48, borderRadius: 16, backgroundColor: C.green, flexDirection: 'row',
    alignItems: 'center', justifyContent: 'center', gap: 8, paddingHorizontal: 16,
  },
  btnO: { backgroundColor: C.orangeSoft },
  btnR: { backgroundColor: C.red },
  btnW: { backgroundColor: C.green2 },
  btnT: { color: '#fff', fontWeight: '800', fontSize: 15 },

  field: {
    borderWidth: 1.5, borderColor: C.line, borderRadius: 16, padding: 12, fontSize: 15,
    color: C.ink, backgroundColor: C.bg, marginBottom: 8,
  },
  opt: {
    flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between',
    borderWidth: 1.5, borderColor: C.line, borderRadius: 18, padding: 12, marginBottom: 8,
  },
  optOn: { borderColor: C.orange, backgroundColor: C.orangeSoft },

  sosCard: {
    minHeight: 208, borderRadius: 32, backgroundColor: C.red, padding: 22, marginTop: 12,
    alignItems: 'center', justifyContent: 'center',
    shadowColor: C.red, shadowOpacity: 0.3, shadowRadius: 12, shadowOffset: { width: 0, height: 6 }, elevation: 6,
  },
  sosRing: { width: 76, height: 76, borderRadius: 38, backgroundColor: 'rgba(255,255,255,0.2)', alignItems: 'center', justifyContent: 'center' },
  sosT: { fontFamily: SERIF, fontSize: 26, color: '#fff', marginTop: 10, textAlign: 'center' },
  sosS: { fontSize: 14, color: '#fff', opacity: 0.92, fontWeight: '600', marginTop: 4, lineHeight: 20, textAlign: 'center' },
  sosBtn: {
    flexDirection: 'row', alignItems: 'center', gap: 8, backgroundColor: '#fff', borderRadius: 99,
    paddingHorizontal: 20, height: 46, marginTop: 14,
  },
  sosPop: { position: 'absolute', left: 0, top: 0, width: 60, height: 60, zIndex: 40 },
  sosPopIn: {
    width: 60, height: 60, borderRadius: 30, backgroundColor: C.red, alignItems: 'center', justifyContent: 'center',
    shadowColor: C.red, shadowOpacity: 0.4, shadowRadius: 10, shadowOffset: { width: 0, height: 4 }, elevation: 8,
  },
  exitBtn: {
    width: 36, height: 36, borderRadius: 18, backgroundColor: C.out, alignItems: 'center', justifyContent: 'center',
  },
  exitAbs: { position: 'absolute', top: TOP, right: 20, zIndex: 50 },
  exitBar: { paddingTop: TOP - 6, paddingBottom: 6, paddingHorizontal: 20, flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', backgroundColor: C.bg },
  sosI: { width: 40, height: 40, borderRadius: 20, backgroundColor: '#fff', alignItems: 'center', justifyContent: 'center' },

  nav: {
    height: 80, backgroundColor: C.card,
    borderTopLeftRadius: 28, borderTopRightRadius: 28, flexDirection: 'row',
    paddingHorizontal: 10, paddingTop: 8, paddingBottom: 12, gap: 4,
    shadowColor: '#2B1D14', shadowOpacity: 0.08, shadowRadius: 16, shadowOffset: { width: 0, height: -4 }, elevation: 8,
  },
  tabB: { flex: 1, borderRadius: 18, alignItems: 'center', justifyContent: 'center', gap: 2, minHeight: 56 },
  tabOn: { backgroundColor: C.green },

  bubble: { maxWidth: '84%', padding: 14, borderRadius: 22 },
  bubbleHer: { alignSelf: 'flex-start', backgroundColor: C.card, borderWidth: 1.5, borderColor: C.line, borderBottomLeftRadius: 6 },
  bubbleMe: { alignSelf: 'flex-end', backgroundColor: C.green, borderBottomRightRadius: 6 },
  say: {
    flexDirection: 'row', alignItems: 'center', gap: 8, marginTop: 10, backgroundColor: C.orangeSoft,
    borderRadius: 99, paddingVertical: 4, paddingLeft: 4, paddingRight: 14, alignSelf: 'flex-start',
  },
  sayI: { width: 32, height: 32, borderRadius: 16, backgroundColor: C.green, alignItems: 'center', justifyContent: 'center' },
  src: {
    flexDirection: 'row', alignItems: 'center', gap: 6, marginTop: 10, backgroundColor: C.greenSoft,
    borderRadius: 10, paddingVertical: 5, paddingHorizontal: 10, alignSelf: 'flex-start',
  },

  comp: {
    marginHorizontal: 12, marginBottom: Platform.OS === 'ios' ? 20 : 12, height: 60, borderRadius: 30,
    backgroundColor: C.card, borderWidth: 1.5, borderColor: C.line, flexDirection: 'row',
    alignItems: 'center', paddingLeft: 16, paddingRight: 6, gap: 8,
  },
  compIn: { flex: 1, fontSize: 15, color: C.ink, paddingVertical: 8 },
  go: { width: 46, height: 46, borderRadius: 23, backgroundColor: C.orange, alignItems: 'center', justifyContent: 'center' },
  recDot: { width: 12, height: 12, borderRadius: 6, backgroundColor: C.red },

  ring: {
    width: 64, height: 64, borderRadius: 32, backgroundColor: C.red, alignItems: 'center', justifyContent: 'center',
  },

  scrim: { flex: 1, backgroundColor: 'rgba(43,29,20,0.5)', justifyContent: 'flex-end' },
  sheet: {
    backgroundColor: C.card, borderTopLeftRadius: 30, borderTopRightRadius: 30,
    padding: 20, paddingBottom: 34, maxHeight: '88%',
  },
  grab: { width: 40, height: 5, borderRadius: 5, backgroundColor: C.line, alignSelf: 'center', marginBottom: 14 },
  sheetH: { fontFamily: SERIF, fontSize: 22, color: C.green, marginBottom: 4 },

  toast: {
    position: 'absolute', alignSelf: 'center', top: TOP + 56, backgroundColor: C.ink,
    borderRadius: 14, paddingVertical: 10, paddingHorizontal: 16, maxWidth: '86%',
  },
});
