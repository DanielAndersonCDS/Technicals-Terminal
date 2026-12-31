//+------------------------------------------------------------------+
//| TrendFollow_H1.mq5 - attach to gold H1. Demo use.                |
//| Sell: EMA20 < EMA50 and close under the prior 10-bar low.        |
//| Buy is the mirror. Stop 2 ATR, then trails 3 ATR. No target.     |
//+------------------------------------------------------------------+
#property strict
#include <Trade/Trade.mqh>

input int    InpChannel = 10;
input int    InpFastEma = 20;
input int    InpSlowEma = 50;
input double InpSlAtr   = 2.0;
input double InpTrailAtr= 3.0;
input double InpRiskPct = 2.0;
input bool   InpUseMinLot  = true;   // Use minimum lot on small balances
input double InpMaxRiskPct = 25.0;   // Skip if minimum lot risks more than this %
input ulong  InpMagic   = 261228;

CTrade trade;
int hFast, hSlow, hAtr;
datetime lastBar=0;

int OnInit()
  {
   hFast=iMA(_Symbol,_Period,InpFastEma,0,MODE_EMA,PRICE_CLOSE);
   hSlow=iMA(_Symbol,_Period,InpSlowEma,0,MODE_EMA,PRICE_CLOSE);
   hAtr=iATR(_Symbol,_Period,14);
   trade.SetExpertMagicNumber(InpMagic);
   trade.SetTypeFillingBySymbol(_Symbol);
   return (hFast==INVALID_HANDLE || hSlow==INVALID_HANDLE || hAtr==INVALID_HANDLE) ? INIT_FAILED : INIT_SUCCEEDED;
  }

void OnTick()
  {
   datetime bar=iTime(_Symbol,_Period,0);
   if(bar==lastBar) return;
   lastBar=bar;

   double fast[1], slow[1], atr[1];
   if(CopyBuffer(hFast,0,1,1,fast)!=1 || CopyBuffer(hSlow,0,1,1,slow)!=1 ||
      CopyBuffer(hAtr,0,1,1,atr)!=1 || atr[0]<=0) return;

   for(int i=PositionsTotal()-1; i>=0; i--)
     {
      ulong ticket=PositionGetTicket(i);
      if(ticket==0 || PositionGetString(POSITION_SYMBOL)!=_Symbol ||
         (ulong)PositionGetInteger(POSITION_MAGIC)!=InpMagic) continue;
      bool buy=PositionGetInteger(POSITION_TYPE)==POSITION_TYPE_BUY;
      double old=PositionGetDouble(POSITION_SL);
      // trail from the best price since entry
      int bars=MathMax(iBarShift(_Symbol,_Period,(datetime)PositionGetInteger(POSITION_TIME)),1);
      double best=buy ? iHigh(_Symbol,_Period,iHighest(_Symbol,_Period,MODE_HIGH,bars,1))
                      : iLow(_Symbol,_Period,iLowest(_Symbol,_Period,MODE_LOW,bars,1));
      double trail=NormalizeDouble(buy ? best-InpTrailAtr*atr[0] : best+InpTrailAtr*atr[0],_Digits);
      if(buy ? trail>old : trail<old)
        {
         double now=SymbolInfoDouble(_Symbol, buy?SYMBOL_BID:SYMBOL_ASK);
         if(buy ? trail<now : trail>now) trade.PositionModify(ticket,trail,0);
         else trade.PositionClose(ticket);   // price already beyond the trail
        }
      return;
     }

   double close=iClose(_Symbol,_Period,1);
   double top=iHigh(_Symbol,_Period,iHighest(_Symbol,_Period,MODE_HIGH,InpChannel,2));
   double bottom=iLow(_Symbol,_Period,iLowest(_Symbol,_Period,MODE_LOW,InpChannel,2));
   int side = (close>top && fast[0]>slow[0]) ? 1 : (close<bottom && fast[0]<slow[0]) ? -1 : 0;
   if(side==0) return;

   ENUM_ORDER_TYPE type = side>0 ? ORDER_TYPE_BUY : ORDER_TYPE_SELL;
   double price=SymbolInfoDouble(_Symbol, side>0?SYMBOL_ASK:SYMBOL_BID);
   double sl=NormalizeDouble(price-side*InpSlAtr*atr[0],_Digits);
   double tp=0;

   double loss=0;
   if(!OrderCalcProfit(type,_Symbol,1.0,price,sl,loss) || loss>=0) return;
   double step=SymbolInfoDouble(_Symbol,SYMBOL_VOLUME_STEP);
   double lots=MathFloor(AccountInfoDouble(ACCOUNT_EQUITY)*InpRiskPct/100.0/(-loss)/step+1e-8)*step;
   lots=MathMin(lots,SymbolInfoDouble(_Symbol,SYMBOL_VOLUME_MAX));
   double minLot=SymbolInfoDouble(_Symbol,SYMBOL_VOLUME_MIN);
   if(lots<minLot)
     {
      double risk=100.0*(-loss)*minLot/AccountInfoDouble(ACCOUNT_EQUITY);
      if(!InpUseMinLot || risk>InpMaxRiskPct)
        {
         PrintFormat("Skipped: minimum lot %.2f would risk %.1f%% of equity",minLot,risk);
         return;
        }
      PrintFormat("Using minimum lot %.2f, risking %.1f%% of equity",minLot,risk);
      lots=minLot;
     }
   if(!trade.PositionOpen(_Symbol,type,lots,price,sl,tp,"TrendFollow"))
      Print("Order failed: ",trade.ResultRetcodeDescription());
  }
//+------------------------------------------------------------------+
