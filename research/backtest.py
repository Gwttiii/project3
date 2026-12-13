"""Historical V1 engine used by the stage 5 simulation. No V1 file launcher."""
from __future__ import annotations
from dataclasses import dataclass
import duckdb
import numpy as np
import pandas as pd

EPS = 1e-12

@dataclass(frozen=True)
class Scenario:
    name: str
    k: int = 25
    excluded_fraction: float = .3
    cost: float = .002
    terminal_zero: bool = False

SCENARIOS = [Scenario('main'), Scenario('cost10bp', cost=.001),
             Scenario('cost30bp', cost=.003), Scenario('hold20', k=20),
             Scenario('hold30', k=30), Scenario('filter20', excluded_fraction=.2),
             Scenario('filter40', excluded_fraction=.4),
             Scenario('terminal_zero', terminal_zero=True)]

def execution_reason(side, j, arrays, ti):
    """Only observed daily prices and limits are used, never tomorrow's return."""
    if not arrays['row_observed'][ti, j]: return 'missing_daily_row'
    if not np.isfinite(arrays['close_price'][ti, j]) or arrays['close_price'][ti, j] <= 0: return 'missing_close'
    if not (arrays['volume_shares'][ti, j] > 0 and arrays['traded_value_cny'][ti, j] > 0): return 'no_actual_trade'
    up, down = arrays['limit_up_price'][ti, j], arrays['limit_down_price'][ti, j]
    if not (np.isfinite(up) and np.isfinite(down) and up > 0 and down > 0): return 'unknown_limit_prices'
    close = arrays['close_price'][ti, j]
    if side == 'buy' and close >= up - .000001: return 'at_upper_limit'
    if side == 'sell' and close <= down + .000001: return 'at_lower_limit'
    return None

def prepare_daily(source, dates, codes):
    con = duckdb.connect()
    con.execute('SET threads=4')
    names = pd.DataFrame({'stock_code': codes})
    con.register('selected_codes', names)
    data = con.execute('''SELECT d.stock_code,d.trade_date,d.return_with_dividend,
          d.close_price,d.volume_shares,d.traded_value_cny,d.limit_up_price,d.limit_down_price,
          d.is_special_treatment,d.status_known,d.recorded_delisting_date,d.company_status_snapshot
          FROM read_parquet(?) d JOIN selected_codes s USING(stock_code)
          WHERE d.trade_date BETWEEN '2018-07-31' AND '2026-10-31' ''', [str(source)]).fetchdf()
    data['trade_date'] = pd.to_datetime(data.trade_date)
    assert not data.duplicated(['stock_code', 'trade_date']).any()
    arrays = {}
    for field in ['return_with_dividend','close_price','volume_shares','traded_value_cny',
                  'limit_up_price','limit_down_price']:
        arrays[field] = data.pivot(index='trade_date',columns='stock_code',values=field).reindex(index=dates,columns=codes).to_numpy(dtype=float)
    for field in ['is_special_treatment','status_known']:
        arrays[field] = data.pivot(index='trade_date',columns='stock_code',values=field).reindex(index=dates,columns=codes).fillna(False).to_numpy(dtype=bool)
    arrays['row_observed'] = data.assign(observed=True).pivot(index='trade_date', columns='stock_code', values='observed').reindex(index=dates, columns=codes).fillna(False).to_numpy(dtype=bool)
    rawret = arrays['return_with_dividend']
    if ((rawret < -1) & np.isfinite(rawret)).any(): raise ValueError('Total return below -100% in selected source')
    # q indexes reinvested total-return wealth. Missing daily returns hold q constant
    # and are separately counted whenever a position is actually exposed.
    q = np.cumprod(1 + np.where(np.isfinite(rawret), rawret, 0), axis=0)
    arrays['q'] = q
    meta = data.sort_values('trade_date').groupby('stock_code').agg(
        last_observed_date=('trade_date','max'),
        recorded_delisting_date=('recorded_delisting_date','max'),
        current_company_status=('company_status_snapshot','last'))
    con.close()
    return arrays, meta

def run_path(scenario, strategy, schedule, dates, codes, arrays, meta, save_detail=True):
    n = len(codes); code_index = {x:i for i,x in enumerate(codes)}
    units = np.zeros(n); pending = np.zeros(n); pending_reason = np.full(n, '', dtype=object)
    pending_formation = np.full(n, np.datetime64('NaT'), dtype='datetime64[ns]')
    forced = np.zeros(n, dtype=bool); forced_effective = np.full(n, len(dates)+1, dtype=int)
    cash = 1.; previous_nav = 1.; nav_rows = []; order_rows = []; holding_rows = []
    missing_rows = []; delist_rows = []; zeroed = np.zeros(n, dtype=bool)
    max_accounting_error = 0.; minimum_cash = 1.; last_formation = pd.NaT
    # No use of a future snapshot delisting date to sell early. The date is used
    # only for a disclosed post-termination zero-recovery sensitivity.
    terminal_ti = np.full(n, len(dates)+1, dtype=int)
    for code, row in meta.iterrows():
        if code not in code_index: continue
        if row.current_company_status == 'D' and pd.notna(row.recorded_delisting_date):
            d = max(pd.Timestamp(row.recorded_delisting_date),pd.Timestamp(row.last_observed_date))
            terminal_ti[code_index[code]] = np.searchsorted(np.asarray(dates,dtype='datetime64[ns]'), np.datetime64(d), side='right')
    for ti, date in enumerate(dates):
        q = arrays['q'][ti]
        # Record missing marks only for actual positions, not for unowned universe.
        for j in np.flatnonzero((units > EPS) & ~np.isfinite(arrays['return_with_dividend'][ti])):
            missing_rows.append({'scenario':scenario.name,'strategy':strategy,'trade_date':date,
                'stock_code':codes[j],'position_value_carried':units[j]*q[j],
                'daily_row_observed':bool(arrays['row_observed'][ti,j]),
                'source_close_price':arrays['close_price'][ti,j],
                'treatment':'hold_last_total_return_mark_not_cash'})
        # Return application is already in current q; no additional dividend cash.
        values = units*q
        for j in np.flatnonzero((units > EPS) & (ti == terminal_ti)):
            delist_rows.append({'scenario':scenario.name,'strategy':strategy,'trade_date':date,
                'stock_code':codes[j],'exposure_at_terminal':values[j],
                'terminal_treatment':'zero_recovery' if scenario.terminal_zero else 'carried_last_mark',
                'provenance':'snapshot_termination_date_and_last_daily_row; final_recovery_unverified'})
            if scenario.terminal_zero:
                units[j]=0; values[j]=0; pending[j]=0; forced[j]=True; zeroed[j]=True
        nav_pre = cash + values.sum()
        day_gross = nav_pre/previous_nav - 1 if ti else 0.
        day_buy = day_sell = day_cost = 0.
        if date in schedule:
            instruction = schedule[date]; last_formation = pd.Timestamp(instruction['formation_date'])
            selected = instruction['strategies'][strategy]
            target = np.zeros(n)
            if selected:
                # Solve cash-aware equal-dollar target including both-sided costs.
                # Even if orders subsequently fail, the target is fixed at this
                # execution close; remaining synthetic units are retried, not daily
                # re-equal-weighted against later NAVs.
                lo, hi = 0., nav_pre/len(selected)
                ids = [code_index[x] for x in selected]
                for _ in range(60):
                    mid = (lo+hi)/2; trial = np.zeros(n); trial[ids]=mid
                    turnover = np.abs(trial-values).sum()
                    if trial.sum()+scenario.cost*turnover > nav_pre: hi=mid
                    else: lo=mid
                target[ids]=lo
            pending = np.divide(target-values,q,out=np.zeros(n),where=q>0)
            pending_reason[:] = 'monthly_target'; pending_formation[:] = np.datetime64(last_formation)
            # A previously observed risk flag blocks re-entry while it remains.
            pending[(forced | zeroed) & (pending>0)] = 0
        # Risk observed after a close is eligible for exit only at a later close.
        for j in np.flatnonzero((units > EPS) & (forced_effective <= ti)):
            pending[j] = -units[j]; pending_reason[j] = 'lagged_observed_special_treatment_exit'
            if pd.isna(pending_formation[j]): pending_formation[j]=np.datetime64(dates[max(0,ti-1)])
        outstanding = np.flatnonzero(np.abs(pending)>EPS)
        # Sells settle into usable simulated cash first. Blocked sells do not.
        for side in ['sell','buy']:
            active = [j for j in outstanding if (pending[j] < -EPS if side=='sell' else pending[j] > EPS)]
            allowed = []
            for j in active:
                reason = execution_reason(side,j,arrays,ti)
                if side=='buy' and (forced[j] or zeroed[j]): reason='observed_risk_blocks_buy'
                if reason:
                    order_rows.append({'scenario':scenario.name,'strategy':strategy,'trade_date':date,
                        'formation_date':pd.Timestamp(pending_formation[j]),'stock_code':codes[j],
                        'side':side,'requested_notional':abs(pending[j])*q[j],
                        'executed_notional':0.,'fee':0.,'unfilled_reason':reason,
                        'order_reason':pending_reason[j]})
                else: allowed.append(j)
            required = sum(pending[j]*q[j] for j in allowed) if side=='buy' else 0.
            fraction = min(1., max(0., cash)/(required*(1+scenario.cost))) if required>0 else 1.
            for j in allowed:
                request_units=abs(pending[j]); request=request_units*q[j]
                execute_units=min(request_units, units[j]) if side=='sell' else request_units*fraction
                amount=execute_units*q[j]; fee=amount*scenario.cost
                if side=='sell':
                    units[j]-=execute_units; pending[j]+=execute_units; cash+=amount-fee; day_sell+=amount
                else:
                    units[j]+=execute_units; pending[j]-=execute_units; cash-=amount+fee; day_buy+=amount
                day_cost+=fee
                order_rows.append({'scenario':scenario.name,'strategy':strategy,'trade_date':date,
                    'formation_date':pd.Timestamp(pending_formation[j]),'stock_code':codes[j],
                    'side':side,'requested_notional':request,'executed_notional':amount,'fee':fee,
                    'unfilled_reason':'cash_constraint' if execute_units < request_units-EPS else '',
                    'order_reason':pending_reason[j]})
        # Today's observed risk is acted on starting tomorrow. Snapshot D alone
        # is never a historical risk announcement.
        observed_risk=arrays['is_special_treatment'][ti] & arrays['status_known'][ti]
        forced_effective[observed_risk] = np.minimum(forced_effective[observed_risk],ti+1)
        forced[observed_risk] = True
        # Clear a risk flag only after an actually observed normal-status close.
        clear = arrays['status_known'][ti] & ~observed_risk & ~zeroed
        forced[clear]=False; forced_effective[clear]=len(dates)+1
        pending[np.abs(pending)<EPS]=0; units[np.abs(units)<EPS]=0
        values=units*q; nav=cash+values.sum()
        error=abs(nav-(nav_pre-day_cost)); max_accounting_error=max(max_accounting_error,error)
        minimum_cash=min(minimum_cash,cash)
        if cash < -1e-9: raise AssertionError(f'Negative cash {scenario.name} {strategy} {date}: {cash}')
        if error > 1e-8: raise AssertionError(f'Accounting mismatch: {error}')
        nav_rows.append({'scenario':scenario.name,'strategy':strategy,'trade_date':date,'nav':nav,
            'daily_return':nav/previous_nav-1 if ti else 0.,'gross_holding_return':day_gross,
            'cash':cash,'equity_value':values.sum(),'equity_weight':values.sum()/nav if nav>0 else 0.,
            'holding_count':int((units>EPS).sum()),'buy_notional':day_buy,'sell_notional':day_sell,
            'fee':day_cost,'traded_notional_over_pre_nav':(day_buy+day_sell)/nav_pre if nav_pre>0 else 0,
            'one_way_turnover':.5*(day_buy+day_sell)/nav_pre if nav_pre>0 else 0,
            'pending_count':int((np.abs(pending)>EPS).sum())})
        if save_detail:
            for j in np.flatnonzero(units>EPS):
                holding_rows.append({'scenario':scenario.name,'strategy':strategy,'trade_date':date,
                    'stock_code':codes[j],'total_return_units':units[j],'value':values[j],
                    'weight':values[j]/nav,'last_formation_date':last_formation})
        previous_nav=nav
    return (pd.DataFrame(nav_rows),pd.DataFrame(order_rows),pd.DataFrame(holding_rows),
            pd.DataFrame(missing_rows),pd.DataFrame(delist_rows),
            {'scenario':scenario.name,'strategy':strategy,'min_cash':minimum_cash,
             'max_accounting_error':max_accounting_error,'source_total_return_missing_position_days':len(missing_rows),
             'terminal_exposures':len(delist_rows)})

