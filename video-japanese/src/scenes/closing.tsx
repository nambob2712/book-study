import {Interactive, useVideoConfig} from 'remotion';
import {Reveal, Stage} from '../layout';

export const ClosingVisual = () => {
  const {fps} = useVideoConfig();
  return <Stage chapter="学習の流れ · 07 / 07"><Reveal>
    <Interactive.Div name="Closing title" premountFor={fps} style={{position: 'absolute', left: 115, top: 220, fontSize: 96, fontWeight: 700, lineHeight: 1.5}}>原文に戻れる、<br />自分のための学習。</Interactive.Div>
    <div style={{position: 'absolute', left: 118, top: 565, width: 1680, display: 'flex', justifyContent: 'space-between', alignItems: 'center', fontSize: 54}}><span>読む</span><span style={{color: '#526a77'}}>→</span><span>問う</span><span style={{color: '#526a77'}}>→</span><span>確かめる</span><span style={{color: '#526a77'}}>→</span><span>思い出す</span></div>
    <div style={{position: 'absolute', left: 118, top: 745, fontSize: 31, color: '#435b68', lineHeight: 1.8}}>Book Keeper · Macで使うPDF学習アプリ<br />紹介・字幕：日本語 ／ アプリのデモ画面：英語</div>
  </Reveal></Stage>;
};
