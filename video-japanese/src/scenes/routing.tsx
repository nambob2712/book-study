import {Interactive, interpolate, useCurrentFrame, useVideoConfig} from 'remotion';
import {Reveal, Stage} from '../layout';

export const RoutingVisual = () => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  return <Stage chapter="仕組み · 04 / 07"><Reveal>
    <Interactive.Div name="Routing title" premountFor={fps} style={{position: 'absolute', left: 110, top: 160, fontSize: 84, fontWeight: 700, lineHeight: 1.5}}>質問の広さに合わせて、<br />読む場所を変える。</Interactive.Div>
    <div style={{position: 'absolute', left: 118, top: 442, width: 1670, borderTop: '1px solid #b8c6cc', paddingTop: 42, display: 'grid', gridTemplateColumns: '420px 80px 710px 80px 280px', alignItems: 'center', columnGap: 18}}>
      <div style={{fontSize: 43, fontWeight: 700}}>特定の箇所・章</div><div style={{fontSize: 58}}>→</div><div style={{fontSize: 40}}>関連する文章を探す</div><div style={{fontSize: 58}}>→</div><div style={{fontSize: 42, color: '#276684'}}>回答・出典</div>
    </div>
    <div style={{position: 'absolute', left: 118, top: 605, width: 1670, borderTop: '1px solid #b8c6cc', paddingTop: 42, display: 'grid', gridTemplateColumns: '420px 80px 710px 80px 280px', alignItems: 'center', columnGap: 18, opacity: interpolate(frame, [9 * fps, 10 * fps], [0, 1], {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'})}}>
      <div style={{fontSize: 43, fontWeight: 700}}>本全体をつなぐ質問</div><div style={{fontSize: 58}}>→</div><div style={{fontSize: 40}}>関係する章を選び、本文を読む</div><div style={{fontSize: 58}}>→</div><div style={{fontSize: 42, color: '#276684'}}>回答・出典</div>
    </div>
    <div style={{position: 'absolute', left: 118, top: 748, fontSize: 28, color: '#435b68', lineHeight: 1.6}}>Claude Haiku の標準設定 · どちらも、許可したページの範囲内。<br />状況に応じて、別の参照方法に切り替えます。</div>
  </Reveal></Stage>;
};
