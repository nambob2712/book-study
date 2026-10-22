import {Interactive, useVideoConfig} from 'remotion';
import {Reveal, Stage} from '../layout';

export const ResultVisual = () => {
  const {fps} = useVideoConfig();
  return <Stage chapter="分かったこと · 05 / 07"><Reveal>
    <Interactive.Div name="Result title" premountFor={fps} style={{position: 'absolute', left: 110, top: 175, fontSize: 88, fontWeight: 700, lineHeight: 1.5}}>必要な部分を選んで、<br />費用を抑える。</Interactive.Div>
    <div style={{position: 'absolute', left: 118, top: 487, width: 1600, paddingTop: 30, borderTop: '1px solid #b8c6cc', fontSize: 43, lineHeight: 1.8}}>一冊の本を使った比較では、関連する章を先に選ぶ方法で<br /><span style={{color: '#276684', fontWeight: 700}}>回答にかかる費用が減りました。</span></div>
    <div style={{position: 'absolute', left: 118, top: 715, fontSize: 35, lineHeight: 1.8, color: '#435b68'}}>出典の評価は、悪くなった項目もあります。<br />ほかの本への効果は、引き続き確かめます。</div>
  </Reveal></Stage>;
};
