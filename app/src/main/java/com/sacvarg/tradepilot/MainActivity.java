package com.sacvarg.tradepilot;

import android.app.Activity;
import android.app.AlertDialog;
import android.graphics.Color;
import android.graphics.Typeface;
import android.os.Bundle;
import android.view.Gravity;
import android.view.View;
import android.widget.*;
import java.text.NumberFormat;
import java.util.*;

public class MainActivity extends Activity {
  private final int bg=Color.rgb(11,18,32), panel=Color.rgb(21,31,48), muted=Color.rgb(130,144,165), green=Color.rgb(57,214,160), red=Color.rgb(255,113,133), white=Color.WHITE;
  private final NumberFormat nf=NumberFormat.getNumberInstance(new Locale("en","IN"));
  private final String[] symbols={"RELIANCE","HDFCBANK","INFY","ICICIBANK","TCS","SBIN"};
  private final String[] names={"Reliance Industries","HDFC Bank","Infosys","ICICI Bank","Tata Consultancy Services","State Bank of India"};
  private final double[] prices={1485.20,1762.40,1841.75,1298.10,4128.60,824.35};
  private final double[] changes={1.42,.86,-.34,1.08,-.62,.55};
  private final int[] scores={82,76,61,79,54,68};
  private final ArrayList<Position> positions=new ArrayList<>();
  private double cash=100000, maxRisk=500;
  private LinearLayout root, body;
  private TextView notice;
  static class Position { String symbol; int qty; double entry; Position(String s,int q,double e){symbol=s;qty=q;entry=e;} double pnl(double mark){return (mark-entry)*qty;} }
  private String money(double v){return "₹"+nf.format(v);}
  @Override public void onCreate(Bundle b){super.onCreate(b); showHome();}
  private TextView text(String s,int size,int color,boolean bold){TextView t=new TextView(this);t.setText(s);t.setTextSize(size);t.setTextColor(color);if(bold)t.setTypeface(null,Typeface.BOLD);return t;}
  private void base(String title){root=new LinearLayout(this);root.setOrientation(1);root.setBackgroundColor(bg);root.setPadding(20,18,20,10);setContentView(root);TextView brand=text("TRADEPILOT   •   PAPER MODE",12,green,true);root.addView(brand);TextView h=text(title,25,white,true);LinearLayout.LayoutParams hp=new LinearLayout.LayoutParams(-1,-2);hp.topMargin=8;hp.bottomMargin=16;root.addView(h,hp);ScrollView sc=new ScrollView(this);body=new LinearLayout(this);body.setOrientation(1);sc.addView(body);root.addView(sc,new LinearLayout.LayoutParams(-1,0,1));LinearLayout nav=new LinearLayout(this);nav.setGravity(Gravity.CENTER);String[] tabs={"Overview","Markets","Positions","Risk"};for(int i=0;i<tabs.length;i++){final int x=i;Button bt=new Button(this);bt.setText(tabs[i]);bt.setTextSize(10);bt.setOnClickListener(v->{if(x==0)showHome();if(x==1)showMarkets();if(x==2)showPositions();if(x==3)showRisk();});nav.addView(bt,new LinearLayout.LayoutParams(0,52,1));}root.addView(nav);}
  private void card(String title,String detail){LinearLayout c=new LinearLayout(this);c.setOrientation(1);c.setPadding(15,14,15,14);c.setBackgroundColor(panel);LinearLayout.LayoutParams p=new LinearLayout.LayoutParams(-1,-2);p.bottomMargin=10;body.addView(c,p);c.addView(text(title,16,white,true));TextView d=text(detail,12,muted,false);d.setPadding(0,7,0,0);c.addView(d);}
  private void button(String label,Runnable action){Button b=new Button(this);b.setText(label);b.setOnClickListener(v->action.run());body.addView(b,new LinearLayout.LayoutParams(-1,-2));}
  private double unrealized(){double x=0;for(Position p:positions)x+=p.pnl(prices[index(p.symbol)]);return x;}
  private int index(String s){for(int i=0;i<symbols.length;i++)if(symbols[i].equals(s))return i;return 0;}
  private void showHome(){base("Trading desk");card("PAPER ACCOUNT EQUITY",money(cash+positions.size()*0+positions.stream().mapToDouble(p->p.qty*prices[index(p.symbol)]).sum()));card("Available cash",money(cash)+"     •     Open positions: "+positions.size());card("Unrealized P&L",money(unrealized()));card("Market brief","Rule-based illustrative sample signals · no live market feed or AI prediction");notice=text("Paper account ready · ₹1,00,000 virtual cash",12,green,false);body.addView(notice);button("Scan sample watchlist",()->{notice.setText("Scan complete · "+Arrays.stream(scores).filter(s->s>=70).count()+" illustrative setups passed demo filter");});button("Browse market",this::showMarkets);card("Important","Demo prices and scores are illustrative. No broker connection and no real orders.");}
  private void showMarkets(){base("Market scanner");card("NSE SAMPLE WATCHLIST","Tap a stock to inspect the illustrative setup and open a paper trade.");for(int i=0;i<symbols.length;i++){final int n=i;card(symbols[i]+"  ·  "+money(prices[i]),names[i]+"\n"+(changes[i]>=0?"+":"")+changes[i]+"%   •   Demo score "+scores[i]+"/100\n"+setup(i));button("Trade "+symbols[i],()->ticket(n));}}
  private String setup(int i){return new String[]{"VWAP reclaim · volume expansion","Relative strength · trend","Momentum weakening","Breakout watch · sector strength","Below VWAP · avoid chasing","Range compression"}[i];}
  private void ticket(int i){EditText q=new EditText(this);q.setInputType(2);q.setText("5");new AlertDialog.Builder(this).setTitle("Paper BUY · "+symbols[i]).setMessage("Indicative demo price: "+money(prices[i])+"\nSetup: "+setup(i)+"\nDemo score: "+scores[i]+"/100\nQuantity:").setView(q).setNegativeButton("Cancel",null).setPositiveButton("Buy paper",(d,w)->{int qty;try{qty=Integer.parseInt(q.getText().toString());}catch(Exception e){qty=0;}double risk=prices[i]*qty*.01;if(qty<1||risk>maxRisk||cash<prices[i]*qty){new AlertDialog.Builder(this).setMessage("Order blocked: check quantity, virtual cash and per-trade risk limit.").setPositiveButton("OK",null).show();return;}cash-=prices[i]*qty;positions.add(new Position(symbols[i],qty,prices[i]));new AlertDialog.Builder(this).setMessage("Paper order filled: BUY "+qty+" "+symbols[i]+" @ "+money(prices[i])).setPositiveButton("OK",(a,b2)->showPositions()).show();}).show();}
  private void showPositions(){base("Open positions");if(positions.isEmpty()){card("No open positions","Open a paper trade from Markets.");return;}for(Position p:new ArrayList<>(positions)){double pnl=p.pnl(prices[index(p.symbol)]);card(p.symbol+"  ·  LONG PAPER",p.qty+" shares · Entry "+money(p.entry)+"\nUnrealized P&L: "+money(pnl));button("Close "+p.symbol+" paper position",()->{cash+=p.qty*prices[index(p.symbol)];positions.remove(p);new AlertDialog.Builder(this).setMessage("Paper position closed. Realized P&L: "+money(pnl)).setPositiveButton("OK",(d,w)->showPositions()).show();});}}
  private void showRisk(){base("Risk controls");card("Per-trade maximum estimated risk",money(maxRisk));SeekBar seek=new SeekBar(this);seek.setMax(2400);seek.setProgress((int)((maxRisk-100)/1));body.addView(seek);TextView val=text("Limit: "+money(maxRisk),16,green,true);body.addView(val);seek.setOnSeekBarChangeListener(new SeekBar.OnSeekBarChangeListener(){public void onProgressChanged(SeekBar s,int p,boolean u){maxRisk=100+p;val.setText("Limit: "+money(maxRisk));}public void onStartTrackingTouch(SeekBar s){}public void onStopTrackingTouch(SeekBar s){}});card("Trading mode","Paper only");card("Broker integration","Not connected");card("Daily loss limit","Not implemented in this prototype");card("Risk note","A demo 1% risk estimate is used to block oversized sample orders. This is not a production risk governor.");}
}
