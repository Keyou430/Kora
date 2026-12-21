import test from 'node:test';
import assert from 'node:assert/strict';
import {timeline,video,durationInFrames,systems,nav,catalog,motion,actors} from '../src/config.ts';

test('24 幕与过渡叠加后精确覆盖 5760 帧',()=>{
  assert.equal(timeline.length,24);
  let start=0;
  for(const [i,s] of timeline.entries()){
    assert.equal(s.id,i+1);
    assert.equal(s.start,start);
    assert.ok(s.frames>video.overlap);
    start+=s.duration-(i===timeline.length-1?0:video.overlap);
    assert.equal(start,s.end*video.fps);
  }
  assert.equal(start,5760);
  assert.equal(durationInFrames,start);
});

test('所有点击均留出移动、悬停、响应时间，并位于演示画布内',()=>{
  for(const s of timeline.slice(1,-1)){
    assert.ok(s.callout.length>=6&&s.callout.length<=10);
    assert.equal(s.views.length,s.cues.filter(c=>!c.hoverOnly).length+1);
    for(const [i,c] of s.cues.entries()){
      assert.ok(c.f-(s.cues[i-1]?.f??0)>=motion.move+motion.hover);
      assert.ok(c.f+motion.ripple<s.frames);
      const edge=Math.max(73,(c.label.length*25+56)/2);
      const inContent=c.x-edge>=0&&c.x+edge<=1280&&c.y>=31&&c.y<=609;
      // 桌面框向上延伸 78 像素、向左延伸 204 像素。只允许已核实的全局入口使用负坐标。
      const inHeader=s.layout==='desk'&&['切换公司','搜索申请'].includes(c.label)&&
        c.y-31>=-78&&c.y+31<=-3&&c.x-edge>=0&&c.x+edge<=1280;
      const inNav=s.layout==='desk'&&['会话','授权管理'].includes(c.label)&&
        c.x-edge>=-204&&c.x+edge<=-20&&c.y>=31&&c.y<=609;
      assert.ok(inContent||inHeader||inNav,s.name+' · '+c.label);
    }
  }
  assert.equal(timeline[8].cues.at(-1).hoverOnly,true);
  assert.equal(timeline[22].cues.at(-1).hoverOnly,true);
});

test('督办由发起人催办，执行人反馈，培训报名必须先提交',()=>{
  const labels=id=>timeline[id-1].cues.map(c=>c.label);
  assert.deepEqual(labels(7),['查看办理详情','催办反馈','提交督办反馈','通过验收']);
  assert.equal(actors[7][0],actors[7][1]);
  assert.notEqual(actors[7][1],actors[7][2]);
  assert.notEqual(actors[7][2],actors[7][3]);
  assert.deepEqual(labels(13).slice(0,3),['报名本期','提交申请','确认签到']);
});

test('公司切换和搜索在顶栏，授权和会话通过全局侧栏进入',()=>{
  const home=timeline[1], access=timeline[17], hr=timeline[20];
  assert.ok(home.cues[0].y<0&&home.cues[2].y<0);
  assert.ok(access.cues[0].x<0);
  assert.notEqual(actors[18][2],actors[18][3]);
  assert.deepEqual(hr.views,['子系统入口','子系统入口','会话','会话']);
  assert.ok(hr.cues[1].x<0);
  assert.equal(hr.cues[1].label,'会话');
});

test('导航、目录及入口数量与确认稿一致',()=>{
  assert.equal(new Set(nav).size,14);
  assert.equal(new Set(systems).size,16);
  assert.equal(catalog.length,6);
  assert.equal(new Set(catalog.flatMap(g=>g.slice(1))).size,18);
});
